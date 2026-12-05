import os
from datetime import datetime, timezone

from ..config import DATA_DIR


def falhar(ponto: str) -> None:
    """Injeção de falhas para os testes da Parte D.

    Derruba o processo em um ponto exato do protocolo, UMA única vez: um arquivo
    marcador no volume impede que a agência caia de novo toda vez que o Docker a
    reiniciar (o que causaria um loop de quedas).

    Uso (PowerShell): $env:FALHA_2PC_0 = "participante-apos-votar"
    Para repetir um cenário, apague o arquivo /dados/falha-*.consumida.
    """
    if os.getenv("FALHA_2PC") != ponto:
        return
    id_agencia = os.getenv("AGENCIA_ID", "0")
    marcador = DATA_DIR / f"falha-{id_agencia}-{ponto}.consumida"
    if marcador.exists():
        return
    marcador.write_text(datetime.now(timezone.utc).isoformat(), encoding="utf-8")
    print(f"[FALHA INJETADA] {ponto}: derrubando a agência {id_agencia} agora", flush=True)
    # os._exit encerra na hora, sem rodar o desligamento do uvicorn: é uma queda,
    # não um encerramento educado. O código 1 faz o restart: on-failure agir.
    os._exit(1)
