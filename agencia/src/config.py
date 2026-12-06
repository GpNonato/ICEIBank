import os
from pathlib import Path

from dotenv import load_dotenv


load_dotenv(Path(__file__).resolve().parents[1] / ".env")

OFFSET = 42
NUMERO_AGENCIAS = 3
PORTA_BASE = int(os.getenv("PORTA_BASE", str(4000 + OFFSET)))
LIMITE_SAQUE = float(os.getenv("LIMITE_SAQUE", "1000"))
LIMITE_TRANSFERENCIA = float(os.getenv("LIMITE_TRANSFERENCIA", "1000"))
LIMITE_SALDO_BAIXO = float(os.getenv("LIMITE_SALDO_BAIXO", "50"))
RABBITMQ_URL = os.getenv("RABBITMQ_URL")
# Eleição de líder (Bully): intervalo do heartbeat e timeout das chamadas entre agências.
BULLY_HEARTBEAT_MS = int(os.getenv("BULLY_HEARTBEAT_MS", "3000"))
BULLY_TIMEOUT_MS = int(os.getenv("BULLY_TIMEOUT_MS", "1000"))

# Two-Phase Commit (configuráveis por variável de ambiente): prazo para um
# participante responder (voto ou decisão), intervalo com que o participante em
# dúvida pergunta ao coordenador e intervalo de reentrega das decisões pendentes.
TIMEOUT_2PC_MS = int(os.getenv("TIMEOUT_2PC_MS", "2000"))
INTERVALO_RESOLUCAO_MS = int(os.getenv("INTERVALO_RESOLUCAO_MS", "3000"))
INTERVALO_REENTREGA_MS = int(os.getenv("INTERVALO_REENTREGA_MS", "3000"))

# Em containers, as agências se enxergam pelo nome do serviço (ex.: agencia-1).
# Fora de containers, 127.0.0.1: no Windows, "localhost" tenta IPv6 (::1) antes e
# cada chamada entre agências perdia centenas de milissegundos, o suficiente para
# estourar o prazo do voto no 2PC.
HOSTS = os.getenv("AGENCIAS_HOSTS", "127.0.0.1,127.0.0.1,127.0.0.1").split(",")

# Onde ficam os arquivos que precisam sobreviver a um reinício (estado e logs).
# Em containers, aponta para um volume (/dados).
DATA_DIR = Path(os.getenv("DATA_DIR", str(Path(__file__).resolve().parents[1] / "data")))

# Segredo compartilhado entre as agências para as rotas internas (Bully e 2PC).
TOKEN_INTERNO = os.getenv("TOKEN_INTERNO", "")

# AGENCIA_URL_<id> sobrescreve a URL completa de uma agência (útil na nuvem, onde
# cada agência tem uma URL própria).
AGENCIAS = [
    {
        "id": id_agencia,
        "url": os.getenv(f"AGENCIA_URL_{id_agencia}")
        or f"http://{HOSTS[id_agencia]}:{PORTA_BASE + id_agencia}",
    }
    for id_agencia in range(NUMERO_AGENCIAS)
]


def agencia_responsavel(id_conta: int) -> int:
    return id_conta % NUMERO_AGENCIAS


def obter_agencia(id_agencia: int) -> dict | None:
    return next((agencia for agencia in AGENCIAS if agencia["id"] == id_agencia), None)


def formatar_reais(valor: float) -> str:
    formatado = f"{valor:,.2f}"
    return formatado.replace(",", "_").replace(".", ",").replace("_", ".")
