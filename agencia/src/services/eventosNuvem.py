import asyncio
import json
import os
from datetime import datetime, timezone


# Publica, em um tópico SNS (na nuvem local, o LocalStack), o resultado de cada
# transferência decidida. É uma notificação de "melhor esforço": acontece FORA do
# caminho crítico do 2PC. Se a nuvem estiver fora do ar, a transferência não é
# afetada (só o comprovante deixa de ser gerado).
#
# Só fica ativo se SNS_TOPIC_ARN estiver definido. O endpoint vem de
# AWS_ENDPOINT_URL (ex.: http://localstack:4566), lido pelo próprio boto3.
TOPICO = os.getenv("SNS_TOPIC_ARN", "")
TIMEOUT_SEGUNDOS = 2


class EventosNuvem:
    def __init__(self, id_agencia: int, relogio, registro) -> None:
        self.id_agencia = id_agencia
        self.relogio = relogio
        self.registro = registro
        self._cliente = None
        self._tarefas: set[asyncio.Task] = set()
        if TOPICO:
            import boto3
            from botocore.config import Config

            # Prazo curto e sem novas tentativas: a nuvem não pode segurar a transferência.
            self._cliente = boto3.client(
                "sns",
                config=Config(
                    connect_timeout=TIMEOUT_SEGUNDOS,
                    read_timeout=TIMEOUT_SEGUNDOS,
                    retries={"max_attempts": 1, "mode": "standard"},
                ),
            )

    def publicar_decisao(self, coord: dict) -> None:
        """Agenda a publicação e retorna na hora: o coordenador segue para a fase 2."""
        if self._cliente is None:
            return
        tarefa = asyncio.get_running_loop().create_task(self._publicar(coord))
        self._tarefas.add(tarefa)
        tarefa.add_done_callback(self._tarefas.discard)

    async def _publicar(self, coord: dict) -> None:
        debito = next(p["operacao"] for p in coord["participantes"] if p["operacao"]["tipo"] == "DEBITO")
        credito = next(p["operacao"] for p in coord["participantes"] if p["operacao"]["tipo"] == "CREDITO")
        evento = {
            "txId": coord["txId"],
            "idOperacao": coord.get("idOperacao"),
            "resultado": coord["decisao"],  # COMMIT ou ABORT
            "idOrigem": debito["idConta"],
            "idDestino": credito["idConta"],
            "valor": debito["valor"],
            "coordenador": self.id_agencia,
            "decididaEm": datetime.now(timezone.utc).isoformat(),
        }
        try:
            # boto3 é síncrono: roda numa thread para não travar o event loop.
            await asyncio.wait_for(
                asyncio.to_thread(self._cliente.publish, TopicArn=TOPICO, Message=json.dumps(evento)),
                timeout=TIMEOUT_SEGUNDOS * 2,
            )
            self.registro.registrar("NUVEM_EVENTO_PUBLICADO", self.relogio.evento_local(), {"txId": coord["txId"]})
        except Exception as erro:  # noqa: BLE001 - qualquer falha da nuvem só é registrada
            self.registro.registrar(
                "NUVEM_PUBLICACAO_FALHOU", self.relogio.evento_local(),
                {"txId": coord["txId"], "erro": type(erro).__name__},
            )
