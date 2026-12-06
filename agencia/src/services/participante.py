import asyncio

import httpx

from ..config import TIMEOUT_2PC_MS, INTERVALO_RESOLUCAO_MS, obter_agencia
from .clienteInterno import cliente_interno
from .falhas import falhar
from .saldo import saldo_disponivel


class Participante:
    """Papel de PARTICIPANTE no 2PC.

    Cada agência envolvida na transferência (a do débito e a do crédito) responde
    a "preparar" (fase 1) e "decidir" (fase 2). Os métodos preparar e decidir são
    síncronos de propósito: no event loop do FastAPI eles rodam do começo ao fim
    sem intercalar com outra requisição, então a checagem de saldo e a reserva
    acontecem juntas.
    """

    def __init__(self, id_agencia: int, relogio, registro, duravel, ao_debitar=None) -> None:
        self.id_agencia = id_agencia
        self.relogio = relogio
        self.registro = registro
        self.duravel = duravel
        self.ao_debitar = ao_debitar
        self._avisou_bloqueio: set[str] = set()
        self._resolvendo = False
        self._tarefa: asyncio.Task | None = None

    # FASE 1: o participante vota. Só vota SIM se tem certeza de que conseguirá
    # aplicar a operação quando o coordenador mandar. E, ao votar SIM, ele se
    # COMPROMETE: grava a promessa em disco ANTES de responder.
    def preparar(self, tx_id: str, operacao: dict, coordenador: int, vetor_envio: list[int] | None) -> dict:
        if vetor_envio:
            self.relogio.ao_receber(vetor_envio)

        # A chave inclui o tipo porque, numa transferência entre contas da MESMA
        # agência, ela participa duas vezes da mesma transação (débito e crédito).
        chave = f"{tx_id}:{operacao['tipo']}"
        existente = self.duravel.participacoes.get(chave)
        if existente:
            # idempotência: o coordenador pode repetir a pergunta
            voto = "NAO" if existente["estado"] == "ABORTADO" else "SIM"
            return {"voto": voto, "motivo": existente.get("motivo"), "vetorEnvio": self.relogio.ao_enviar()}

        conta = self.duravel.contas.get(operacao["idConta"])
        motivo = None
        if conta is None:
            motivo = f"Conta {operacao['idConta']} não encontrada na Agência {self.id_agencia}."
        elif operacao["tipo"] == "DEBITO" and saldo_disponivel(conta) < operacao["valor"]:
            motivo = "Saldo insuficiente."

        if motivo:
            self.duravel.participacoes[chave] = {
                "txId": tx_id, "coordenador": coordenador, "operacao": operacao,
                "estado": "ABORTADO", "motivo": motivo,
            }
            self.duravel.salvar()
            self.registro.registrar("2PC_VOTO_NAO", self.relogio.evento_local(), {"txId": tx_id, "motivo": motivo})
            return {"voto": "NAO", "motivo": motivo, "vetorEnvio": self.relogio.ao_enviar()}

        if operacao["tipo"] == "DEBITO":
            conta["reservado"] = conta.get("reservado", 0) + operacao["valor"]  # dinheiro "travado"
        self.duravel.participacoes[chave] = {
            "txId": tx_id, "coordenador": coordenador, "operacao": operacao, "estado": "PREPARADO",
        }
        self.duravel.salvar()  # promessa durável ANTES de responder SIM
        self.registro.registrar("2PC_VOTO_SIM", self.relogio.evento_local(), {"txId": tx_id, "operacao": operacao})
        falhar("participante-apos-votar")  # caiu depois de se comprometer, antes de responder
        return {"voto": "SIM", "vetorEnvio": self.relogio.ao_enviar()}

    # FASE 2: o coordenador comunica a decisão final. Aplica (ou descarta) a
    # operação preparada. Idempotente: receber a mesma decisão duas vezes é seguro.
    def decidir(self, tx_id: str, decisao: str, vetor_envio: list[int] | None) -> dict:
        if vetor_envio:
            self.relogio.ao_receber(vetor_envio)

        minhas = [p for p in self.duravel.participacoes.values() if p["txId"] == tx_id]
        if not minhas:
            # ABORT de algo que nunca preparei (ex.: caí antes de gravar o voto): nada a desfazer.
            if decisao == "ABORT":
                return {"ok": True, "vetorEnvio": self.relogio.ao_enviar()}
            return {"erro": "Transação desconhecida por este participante."}

        falhar("participante-antes-de-aplicar")  # caiu com a decisão em mãos, sem aplicá-la
        debitadas = []
        for p in minhas:
            if p["estado"] != "PREPARADO":
                continue  # já aplicada (decisão repetida) ou votou NAO
            conta = self.duravel.contas[p["operacao"]["idConta"]]
            tipo, valor = p["operacao"]["tipo"], p["operacao"]["valor"]
            if decisao == "COMMIT":
                if tipo == "DEBITO":
                    conta["saldo"] -= valor
                    conta["reservado"] -= valor
                    debitadas.append(conta)
                else:
                    conta["saldo"] += valor
                p["estado"] = "COMMITADO"
            else:
                if tipo == "DEBITO":
                    conta["reservado"] -= valor
                p["estado"] = "ABORTADO"
            self.registro.registrar(
                f"2PC_{decisao}_APLICADO", self.relogio.evento_local(),
                {"txId": tx_id, "tipo": tipo, "idConta": p["operacao"]["idConta"], "valor": valor},
            )
        self.duravel.salvar()  # saldo, reserva e estado da transação mudam juntos, de forma atômica
        if self.ao_debitar:
            for conta in debitadas:
                self.ao_debitar(conta)
        return {"ok": True, "vetorEnvio": self.relogio.ao_enviar()}

    async def resolver_em_duvida(self) -> None:
        """Votou SIM e nunca recebeu a decisão (coordenador caiu, rede falhou...)?

        Então está "em dúvida" e não pode decidir sozinho. Só resta perguntar ao
        coordenador, repetidamente, até conseguir resposta.
        """
        if self._resolvendo:
            return
        self._resolvendo = True
        try:
            pendentes = [p for p in self.duravel.participacoes.values() if p["estado"] == "PREPARADO"]
            async with cliente_interno(TIMEOUT_2PC_MS / 1000) as cliente:
                for p in pendentes:
                    if p["estado"] != "PREPARADO":
                        continue  # a decisão chegou enquanto consultávamos outra transação
                    coordenador = obter_agencia(p["coordenador"])
                    try:
                        resposta = await cliente.get(f"{coordenador['url']}/2pc/status/{p['txId']}")
                        resposta.raise_for_status()
                        decisao = resposta.json().get("decisao")
                    except (httpx.HTTPError, ValueError):
                        if p["txId"] not in self._avisou_bloqueio:
                            self._avisou_bloqueio.add(p["txId"])
                            self.registro.registrar(
                                "2PC_BLOQUEADA_AGUARDANDO_COORDENADOR", self.relogio.evento_local(),
                                {"txId": p["txId"], "coordenador": p["coordenador"]},
                            )
                        continue
                    if decisao in ("COMMIT", "ABORT"):
                        self.registro.registrar(
                            "2PC_RESOLVIDA_POR_CONSULTA", self.relogio.evento_local(),
                            {"txId": p["txId"], "decisao": decisao},
                        )
                        self.decidir(p["txId"], decisao, None)
                        self._avisou_bloqueio.discard(p["txId"])
        finally:
            self._resolvendo = False

    async def _laco_resolucao(self) -> None:
        while True:
            try:
                await self.resolver_em_duvida()
            except Exception as erro:  # noqa: BLE001 - o laço não pode parar
                print(f"[2PC] falha ao resolver transações em dúvida: {erro!r}", flush=True)
            await asyncio.sleep(INTERVALO_RESOLUCAO_MS / 1000)

    def iniciar_resolucao(self) -> None:
        self._tarefa = asyncio.create_task(self._laco_resolucao())

    def parar(self) -> None:
        if self._tarefa:
            self._tarefa.cancel()
