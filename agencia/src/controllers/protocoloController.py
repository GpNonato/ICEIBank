from fastapi import Request
from fastapi.responses import JSONResponse

from ..models import DecidirEntrada, PrepararEntrada


# Rotas internas do 2PC (chamadas apenas por outras agências, com o token interno).
async def preparar(dados: PrepararEntrada, request: Request):
    return request.app.state.participante.preparar(
        dados.txId, dados.operacao.model_dump(), dados.coordenador, dados.vetorEnvio,
    )


async def decidir(dados: DecidirEntrada, request: Request):
    resultado = request.app.state.participante.decidir(dados.txId, dados.decisao, dados.vetorEnvio)
    if "erro" in resultado:
        return JSONResponse(status_code=409, content=resultado, media_type="application/json; charset=utf-8")
    return resultado


async def status(tx_id: str, request: Request):
    return request.app.state.coordenador.status_de(tx_id)


async def transacoes(request: Request):
    estado = request.app.state
    return {
        "idAgencia": estado.id_agencia,
        "lider": estado.bully.obter_lider_atual(),
        "coordenacoes": list(estado.duravel.coordenacoes.values()),
        "participacoes": list(estado.duravel.participacoes.values()),
        # Saldo e reserva de cada conta, para conferir o invariante nos testes de falha.
        "contas": [
            {"id": c["id"], "saldo": c["saldo"], "reservado": c.get("reservado", 0)}
            for c in estado.duravel.contas.values()
        ],
        "vetor": estado.relogio.obter_vetor_atual(),
    }
