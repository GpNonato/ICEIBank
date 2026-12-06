"""Função Lambda acionada pela fila SQS "comprovantes".

Cada mensagem é o resultado de uma transferência, publicado pela agência
coordenadora no tópico SNS. Para cada uma:
  1. grava o comprovante (JSON) no bucket S3;
  2. registra um índice no DynamoDB, com chave txId.

SQS entrega "pelo menos uma vez", então a função precisa ser IDEMPOTENTE.
O boto3 já vem no runtime Python da Lambda: o pacote não precisa de dependências.
"""
import json
import os
from datetime import datetime, timezone

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

BUCKET = os.environ.get("BUCKET", "iceibank-comprovantes")
TABELA = os.environ.get("TABELA", "comprovantes")
# Definido pelo LocalStack dentro da Lambda; ausente na AWS real.
ENDPOINT = os.environ.get("AWS_ENDPOINT_URL")

# Contra um endpoint local, o S3 precisa de endereçamento por caminho (bucket na URL).
s3 = boto3.client("s3", config=Config(s3={"addressing_style": "path"}) if ENDPOINT else None)
tabela = boto3.resource("dynamodb").Table(TABELA)


def ler_evento(corpo: str) -> dict:
    externo = json.loads(corpo)
    # Sem "raw message delivery", o SNS embrulha o evento num envelope com o campo Message.
    return json.loads(externo["Message"]) if "Message" in externo else externo


def handler(event, context):
    falhas = []
    for registro in event["Records"]:
        try:
            ev = ler_evento(registro["body"])
            comprovante = {
                **ev,
                "emitidoEm": datetime.now(timezone.utc).isoformat(),
                "mensagem": "Transferencia concluida." if ev["resultado"] == "COMMIT" else "Transferencia nao realizada.",
            }
            s3.put_object(
                Bucket=BUCKET,
                Key=f"comprovantes/{ev['txId']}.json",
                Body=json.dumps(comprovante, ensure_ascii=False).encode("utf-8"),
                ContentType="application/json",
            )
            try:
                tabela.put_item(
                    Item={
                        "txId": ev["txId"],
                        "resultado": ev["resultado"],
                        # DynamoDB não aceita float: o valor vai como texto.
                        "valor": str(ev["valor"]),
                        "idOrigem": ev["idOrigem"],
                        "idDestino": ev["idDestino"],
                        "emitidoEm": comprovante["emitidoEm"],
                    },
                    ConditionExpression="attribute_not_exists(txId)",  # reentrega da mesma mensagem: ignora
                )
            except ClientError as erro:
                if erro.response["Error"]["Code"] != "ConditionalCheckFailedException":
                    raise
        except Exception as erro:  # noqa: BLE001
            print(f"falha ao processar {registro.get('messageId')}: {erro!r}")
            falhas.append({"itemIdentifier": registro["messageId"]})  # só esta mensagem volta para a fila
    return {"batchItemFailures": falhas}
