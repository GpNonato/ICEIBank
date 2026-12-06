import httpx
from fastapi import HTTPException, Query, Request

from ..config import (
    AGENCIAS,
    INTERVALO_REENTREGA_MS,
    INTERVALO_RESOLUCAO_MS,
    LIMITE_SALDO_BAIXO,
    LIMITE_SAQUE,
    LIMITE_TRANSFERENCIA,
    TIMEOUT_2PC_MS,
    agencia_responsavel,
)
from ..services.authService import gerar_token_agencia


async def historico_conta(id_conta: int, request: Request):
    estado = request.app.state
    if agencia_responsavel(id_conta) != estado.id_agencia:
        raise HTTPException(400, f"Conta {id_conta} não pertence a esta agência.")
    if id_conta not in estado.contas:
        raise HTTPException(404, "Conta não encontrada nesta agência.")
    return {
        "idConta": id_conta,
        "agencia": estado.id_agencia,
        "eventos": estado.registro.listar_por_conta(id_conta),
    }


async def consultar_limites():
    return {
        "limiteSaque": LIMITE_SAQUE,
        "limiteTransferencia": LIMITE_TRANSFERENCIA,
        "limiteSaldoBaixo": LIMITE_SALDO_BAIXO,
    }


async def consultar_status(request: Request):
    estado = request.app.state
    return {
        "agencia": estado.id_agencia,
        "url": AGENCIAS[estado.id_agencia]["url"],
        "status": "disponível",
        "relogioVetorial": estado.relogio.obter_vetor_atual(),
        "quantidadeContas": len(estado.contas),
    }


async def consultar_saude(request: Request):
    """Endpoint público de saúde, usado pelo healthcheck do docker compose.

    Responde 200 se a agência está no ar e consegue gravar o estado em disco;
    também mostra a líder conhecida e quantas transações 2PC ainda não terminaram.
    """
    estado = request.app.state
    try:
        estado.duravel.salvar()
        disco = "ok"
    except OSError as erro:
        disco = f"falha: {erro}"
    em_duvida = sum(1 for p in estado.duravel.participacoes.values() if p["estado"] == "PREPARADO")
    aguardando = sum(1 for c in estado.duravel.coordenacoes.values() if c["estado"] in ("PREPARANDO", "DECIDIDA"))
    corpo = {
        "agencia": estado.id_agencia,
        "status": "ok" if disco == "ok" else "degradada",
        "disco": disco,
        "lider": estado.bully.obter_lider_atual(),
        "transacoesEmDuvida": em_duvida,
        "decisoesAguardandoConfirmacao": aguardando,
        "prazos2pcMs": {
            "timeout": TIMEOUT_2PC_MS,
            "resolucao": INTERVALO_RESOLUCAO_MS,
            "reentrega": INTERVALO_REENTREGA_MS,
        },
    }
    if disco != "ok":
        raise HTTPException(503, corpo["disco"])
    return corpo


async def listar_contas_internas(
    nomeAluno: str,
    request: Request,
    timestampVetorial: list[int] = Query(),
):
    estado = request.app.state
    estado.relogio.ao_receber(timestampVetorial)
    contas = [
        conta for conta in estado.contas.values()
        if conta["nomeAluno"].casefold() == nomeAluno.casefold()
    ]
    return {
        "contas": contas,
        "timestampVetorial": estado.relogio.ao_enviar(),
    }


async def extrato_consolidado(nome_aluno: str, request: Request):
    estado = request.app.state
    contas = []
    token_agencia = gerar_token_agencia(estado.id_agencia)

    for agencia in AGENCIAS:
        if agencia["id"] == estado.id_agencia:
            contas.extend(
                conta for conta in estado.contas.values()
                if conta["nomeAluno"].casefold() == nome_aluno.casefold()
            )
            continue

        timestamp_envio = estado.relogio.ao_enviar()
        try:
            async with httpx.AsyncClient(trust_env=False) as cliente:
                resposta = await cliente.get(
                    f"{agencia['url']}/interno/contas",
                    headers={"Authorization": f"Bearer {token_agencia}"},
                    params={"nomeAluno": nome_aluno, "timestampVetorial": timestamp_envio},
                )
                resposta.raise_for_status()
            dados = resposta.json()
            estado.relogio.ao_receber(dados["timestampVetorial"])
            contas.extend(dados["contas"])
        except httpx.HTTPError as erro:
            raise HTTPException(
                502,
                f"Não foi possível consultar a agência {agencia['id']}.",
            ) from erro

    contas_ordenadas = sorted(contas, key=lambda conta: conta["id"])
    return {
        "nomeAluno": nome_aluno,
        "contas": contas_ordenadas,
        "saldoTotal": sum(conta["saldo"] for conta in contas_ordenadas),
    }
