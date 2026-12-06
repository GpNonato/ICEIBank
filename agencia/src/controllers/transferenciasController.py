import httpx
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

from ..config import LIMITE_TRANSFERENCIA, formatar_reais, obter_agencia
from ..models import TransferenciaEntrada
from ..services.clienteInterno import cliente_interno


# Prazo para a líder concluir a transação quando o pedido é encaminhado a ela.
TIMEOUT_ENCAMINHAMENTO_SEGUNDOS = 15


def _resposta(status: int, corpo: dict) -> JSONResponse:
    return JSONResponse(status_code=status, content=corpo, media_type="application/json; charset=utf-8")


def _corpo_do_resultado(resumo: dict, repetida: bool = False) -> tuple[int, dict]:
    """Traduz o resumo do coordenador para o que o cliente recebe.

    200 com COMMIT se concluiu; 422 com ABORT e os motivos se foi abortada. O campo
    "erro" no 422 é o que o frontend e o app Flutter exibem.
    """
    if resumo["resultado"] == "COMMIT":
        return 200, {**resumo, "mensagem": "Transferência concluída (2PC: COMMIT).", "repetida": repetida}
    motivos = "; ".join(m for m in resumo["motivos"] if m) or "transação abortada"
    return 422, {**resumo, "erro": f"Transferência não realizada: {motivos}", "repetida": repetida}


async def executar_transferencia(estado, dados: TransferenciaEntrada) -> tuple[int, dict]:
    """Qualquer agência recebe o pedido do cliente, mas quem COORDENA o 2PC é sempre
    a líder eleita pelo Bully. Se esta agência não for a líder, encaminha o pedido."""
    if dados.valor <= 0:
        raise HTTPException(400, "O valor da transferência deve ser positivo.")
    if dados.valor > LIMITE_TRANSFERENCIA:
        raise HTTPException(
            400, f"Limite de transferência por operação: R$ {formatar_reais(LIMITE_TRANSFERENCIA)}.",
        )
    if dados.idOrigem == dados.idDestino:
        raise HTTPException(400, "Origem e destino devem ser diferentes.")

    lider = estado.bully.obter_lider_atual()
    if lider is None:
        raise HTTPException(503, "Sem líder eleito no momento. Tente novamente.")
    if lider == estado.id_agencia:
        return await coordenar_aqui(estado, dados)

    try:
        async with cliente_interno(TIMEOUT_ENCAMINHAMENTO_SEGUNDOS) as cliente:
            resposta = await cliente.post(
                f"{obter_agencia(lider)['url']}/2pc/coordenar", json=dados.model_dump(),
            )
        return resposta.status_code, resposta.json()
    except (httpx.HTTPError, ValueError) as erro:
        raise HTTPException(
            503, "Coordenador indisponível. Nada foi aplicado ou o 2PC resolverá sozinho; tente novamente.",
        ) from erro


async def coordenar_aqui(estado, dados: TransferenciaEntrada) -> tuple[int, dict]:
    # Idempotência: o app reenvia a mesma transferência (mesmo idOperacao) quando a
    # resposta se perde. A líder devolve o resultado já decidido em vez de transferir de novo.
    if dados.idOperacao:
        anterior = estado.coordenador.buscar_por_operacao(dados.idOperacao)
        if anterior is not None:
            if anterior["decisao"] is None:
                raise HTTPException(409, "Transferência com este identificador está em processamento.")
            return _corpo_do_resultado(estado.coordenador.resumo(anterior), repetida=True)

    resumo = await estado.coordenador.coordenar(dados.idOrigem, dados.idDestino, dados.valor, dados.idOperacao)
    return _corpo_do_resultado(resumo)


async def transferir(dados: TransferenciaEntrada, request: Request):
    status, corpo = await executar_transferencia(request.app.state, dados)
    return _resposta(status, corpo)


async def coordenar_a_requisicao(dados: TransferenciaEntrada, request: Request):
    """Rota interna: outra agência pede para esta líder coordenar."""
    estado = request.app.state
    if estado.bully.obter_lider_atual() != estado.id_agencia:
        raise HTTPException(409, "Esta agência não é a líder.")
    status, corpo = await coordenar_aqui(estado, dados)
    return _resposta(status, corpo)


SITUACOES = {
    "PREPARANDO": "em andamento (fase de votação)",
    "DECIDIDA": "decidida, aguardando a confirmação de algum participante",
    "CONCLUIDA": "concluída",
}


def _detalhes(estado, coord: dict) -> dict:
    debito = next(p["operacao"] for p in coord["participantes"] if p["operacao"]["tipo"] == "DEBITO")
    credito = next(p["operacao"] for p in coord["participantes"] if p["operacao"]["tipo"] == "CREDITO")
    situacao = SITUACOES[coord["estado"]]
    if coord["decisao"]:
        situacao = f"{'efetivada' if coord['decisao'] == 'COMMIT' else 'abortada'} ({coord['decisao']}) · {situacao}"
    return {
        **estado.coordenador.resumo(coord),
        "idOrigem": debito["idConta"],
        "idDestino": credito["idConta"],
        "valor": debito["valor"],
        "estado": coord["estado"],
        "situacao": situacao,
        "coordenador": estado.id_agencia,
    }


async def consultar_transferencia(id_operacao: str, request: Request):
    """Consulta pelo idOperacao (enviado pelo cliente) ou pelo txId (devolvido pelo 2PC).

    Quem guarda o resultado é a agência que coordenou; se não for esta, pergunta à líder.
    """
    estado = request.app.state
    coord = estado.duravel.coordenacoes.get(id_operacao) or estado.coordenador.buscar_por_operacao(id_operacao)
    if coord is not None:
        return _detalhes(estado, coord)

    lider = estado.bully.obter_lider_atual()
    if lider is not None and lider != estado.id_agencia:
        try:
            async with cliente_interno(TIMEOUT_ENCAMINHAMENTO_SEGUNDOS) as cliente:
                resposta = await cliente.get(f"{obter_agencia(lider)['url']}/2pc/transferencias/{id_operacao}")
            if resposta.status_code == 200:
                return resposta.json()
        except (httpx.HTTPError, ValueError):
            pass
    raise HTTPException(404, "Transferência não encontrada.")


async def consultar_transferencia_interna(id_operacao: str, request: Request):
    estado = request.app.state
    coord = estado.duravel.coordenacoes.get(id_operacao) or estado.coordenador.buscar_por_operacao(id_operacao)
    if coord is None:
        raise HTTPException(404, "Transferência não encontrada nesta agência.")
    return _detalhes(estado, coord)
