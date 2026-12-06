"""Função Lambda exposta pelo API Gateway: GET /comprovantes/{txId}.

Procura o índice no DynamoDB (rápido, por chave) e devolve o comprovante
completo guardado no S3. Responde 404 se o txId não existir.
Usa a integração "proxy" do API Gateway: o evento traz pathParameters e a
resposta precisa ter statusCode, headers e body (texto).
"""
import json
import os

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

BUCKET = os.environ.get("BUCKET", "iceibank-comprovantes")
TABELA = os.environ.get("TABELA", "comprovantes")
ENDPOINT = os.environ.get("AWS_ENDPOINT_URL")

s3 = boto3.client("s3", config=Config(s3={"addressing_style": "path"}) if ENDPOINT else None)
tabela = boto3.resource("dynamodb").Table(TABELA)


def resposta(status: int, corpo: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json; charset=utf-8"},
        "body": json.dumps(corpo, ensure_ascii=False, default=str),  # Decimal do DynamoDB vira texto
    }


def handler(event, context):
    tx_id = (event.get("pathParameters") or {}).get("txId")
    if not tx_id:
        return resposta(400, {"erro": "Informe o txId na URL: /comprovantes/{txId}."})

    indice = tabela.get_item(Key={"txId": tx_id}).get("Item")
    if indice is None:
        return resposta(404, {"erro": f"Comprovante {tx_id} não encontrado."})

    try:
        objeto = s3.get_object(Bucket=BUCKET, Key=f"comprovantes/{tx_id}.json")
        comprovante = json.loads(objeto["Body"].read())
    except ClientError:
        # O índice existe, mas o arquivo não: devolve o que o índice sabe.
        comprovante = {**indice, "observacao": "arquivo do comprovante não encontrado no S3"}
    return resposta(200, comprovante)
