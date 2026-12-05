import asyncio
from uuid import uuid4

import httpx

from ..config import TIMEOUT_2PC_MS, INTERVALO_REENTREGA_MS, agencia_responsavel, obter_agencia
from .clienteInterno import cliente_interno
from .falhas import falhar


class Coordenador:
    """Papel de COORDENADOR no 2PC: quem conduz a transação e decide.

    No ICEIBank, é a agência que o Bully elegeu como líder.
    """

    def __init__(self, id_agencia: int, relogio, registro, duravel, eventos_nuvem=None) -> None:
        self.id_agencia = id_agencia
        self.relogio = relogio
        self.registro = registro
        self.duravel = duravel
        self.eventos_nuvem = eventos_nuvem
        self._reentregando = False
        self._tarefa: asyncio.Task | None = None

    def _cliente(self) -> httpx.AsyncClient:
        return cliente_interno(TIMEOUT_2PC_MS / 1000)

    async def _pedir_voto(self, cliente, tx_id: str, p: dict) -> None:
        try:
            vetor_envio = self.relogio.ao_enviar()
            self.registro.registrar(
                "2PC_PREPARAR_ENVIADO", vetor_envio,
                {"txId": tx_id, "para": p["agencia"], "operacao": p["operacao"]},
            )
            resposta = await cliente.post(
                f"{obter_agencia(p['agencia'])['url']}/2pc/preparar",
                json={"txId": tx_id, "operacao": p["operacao"], "coordenador": self.id_agencia, "vetorEnvio": vetor_envio},
            )
            resposta.raise_for_status()
            dados = resposta.json()
            self.relogio.ao_receber(dados["vetorEnvio"])
            p["voto"] = dados["voto"]
            p["motivo"] = dados.get("motivo")
        except (httpx.HTTPError, ValueError, KeyError):
            # sem resposta (válida) dentro do prazo conta como voto NAO
            p["voto"] = "NAO"
            p["motivo"] = f"Agência {p['agencia']} não respondeu a tempo."
            self.registro.registrar(
                "2PC_VOTO_TIMEOUT", self.relogio.evento_local(), {"txId": tx_id, "agencia": p["agencia"]},
            )

    async def _entregar_decisao(self, cliente, coord: dict, p: dict) -> None:
        if p["confirmou"]:
            return
        try:
            vetor_envio = self.relogio.ao_enviar()
            self.registro.registrar(
                "2PC_DECISAO_ENVIADA", vetor_envio,
                {"txId": coord["txId"], "para": p["agencia"], "decisao": coord["decisao"]},
            )
            resposta = await cliente.post(
                f"{obter_agencia(p['agencia'])['url']}/2pc/decidir",
                json={"txId": coord["txId"], "decisao": coord["decisao"], "vetorEnvio": vetor_envio},
            )
            resposta.raise_for_status()
            dados = resposta.json()
            if dados.get("vetorEnvio"):
                self.relogio.ao_receber(dados["vetorEnvio"])
            p["confirmou"] = True
        except (httpx.HTTPError, ValueError):
            pass  # participante fora do ar: a reentrega periódica tenta de novo

    def _concluir_se_tudo_confirmado(self, coord: dict) -> None:
        if coord["estado"] == "DECIDIDA" and all(p["confirmou"] for p in coord["participantes"]):
            coord["estado"] = "CONCLUIDA"
            self.duravel.salvar()
            self.registro.registrar(
                "2PC_CONCLUIDA", self.relogio.evento_local(), {"txId": coord["txId"], "decisao": coord["decisao"]},
            )
        elif coord["estado"] == "DECIDIDA":
            self.duravel.salvar()  # guarda quem já confirmou, para não reenviar à toa

    @staticmethod
    def resumo(coord: dict) -> dict:
        return {
            "txId": coord["txId"],
            "idOperacao": coord.get("idOperacao"),
            "resultado": coord["decisao"],
            "motivos": [p["motivo"] for p in coord["participantes"] if p["voto"] != "SIM"],
            "pendentesDeConfirmacao": [p["agencia"] for p in coord["participantes"] if not p["confirmou"]],
        }

    def buscar_por_operacao(self, id_operacao: str) -> dict | None:
        return next(
            (c for c in self.duravel.coordenacoes.values() if c.get("idOperacao") == id_operacao), None,
        )

    async def coordenar(self, id_origem: int, id_destino: int, valor: float, id_operacao: str | None = None) -> dict:
        tx_id = str(uuid4())
        coord = {
            "txId": tx_id,
            "idOperacao": id_operacao or tx_id,
            "estado": "PREPARANDO",
            "decisao": None,
            "participantes": [
                {
                    "agencia": agencia_responsavel(id_origem),
                    "operacao": {"tipo": "DEBITO", "idConta": id_origem, "valor": valor},
                    "voto": None, "motivo": None, "confirmou": False,
                },
                {
                    "agencia": agencia_responsavel(id_destino),
                    "operacao": {"tipo": "CREDITO", "idConta": id_destino, "valor": valor},
                    "voto": None, "motivo": None, "confirmou": False,
                },
            ],
        }
        self.duravel.coordenacoes[tx_id] = coord
        self.duravel.salvar()
        self.registro.registrar(
            "2PC_INICIO", self.relogio.evento_local(),
            {"txId": tx_id, "idOrigem": id_origem, "idDestino": id_destino, "valor": valor},
        )

        async with self._cliente() as cliente:
            # FASE 1: pergunta a todos os participantes se podem se comprometer
            await asyncio.gather(*(self._pedir_voto(cliente, tx_id, p) for p in coord["participantes"]))
            falhar("coordenador-antes-de-decidir")

            # DECISÃO: commit só se TODOS votaram SIM; qualquer outra coisa é abort.
            # Gravar a decisão em disco é o ponto sem volta da transação.
            coord["decisao"] = "COMMIT" if all(p["voto"] == "SIM" for p in coord["participantes"]) else "ABORT"
            coord["estado"] = "DECIDIDA"
            self.duravel.salvar()
            self.registro.registrar(f"2PC_DECISAO_{coord['decisao']}", self.relogio.evento_local(), {"txId": tx_id})
            falhar("coordenador-apos-decidir")
            if self.eventos_nuvem:
                self.eventos_nuvem.publicar_decisao(coord)  # notificação opcional, fora do caminho crítico

            # FASE 2: comunica a decisão a todos
            await asyncio.gather(*(self._entregar_decisao(cliente, coord, p) for p in coord["participantes"]))
        self._concluir_se_tudo_confirmado(coord)
        return self.resumo(coord)

    async def reentregar_pendentes(self) -> None:
        """Reenvia decisões que algum participante ainda não confirmou."""
        if self._reentregando:
            return
        self._reentregando = True
        try:
            pendentes = [c for c in self.duravel.coordenacoes.values() if c["estado"] == "DECIDIDA"]
            if not pendentes:
                return
            async with self._cliente() as cliente:
                for coord in pendentes:
                    faltando = [p for p in coord["participantes"] if not p["confirmou"]]
                    await asyncio.gather(*(self._entregar_decisao(cliente, coord, p) for p in faltando))
                    self._concluir_se_tudo_confirmado(coord)
        finally:
            self._reentregando = False

    def recuperar(self) -> None:
        """Chamado UMA vez, ao subir, antes de aceitar requisições.

        Transações que estavam na fase 1 quando a agência caiu nunca chegaram a uma
        decisão: por segurança, são abortadas ("aborto presumido"). As que já tinham
        decisão gravada continuam DECIDIDA e são entregues pela reentrega.
        """
        mudou = False
        for coord in self.duravel.coordenacoes.values():
            if coord["estado"] == "PREPARANDO":
                coord["decisao"] = "ABORT"
                coord["estado"] = "DECIDIDA"
                mudou = True
                self.registro.registrar("2PC_ABORTO_PRESUMIDO", self.relogio.evento_local(), {"txId": coord["txId"]})
        if mudou:
            self.duravel.salvar()

    def status_de(self, tx_id: str) -> dict:
        """Resposta à pergunta de um participante em dúvida: "qual foi a decisão?"."""
        coord = self.duravel.coordenacoes.get(tx_id)
        if coord is None:
            return {"decisao": "ABORT", "observacao": "transação desconhecida (aborto presumido)"}
        if coord["decisao"]:
            return {"decisao": coord["decisao"]}
        return {"decisao": "EM_ANDAMENTO"}

    async def _laco_reentrega(self) -> None:
        while True:
            await asyncio.sleep(INTERVALO_REENTREGA_MS / 1000)
            try:
                await self.reentregar_pendentes()
            except Exception as erro:  # noqa: BLE001 - o laço não pode parar
                print(f"[2PC] falha na reentrega de decisões: {erro!r}", flush=True)

    def iniciar_reentrega(self) -> None:
        self._tarefa = asyncio.create_task(self._laco_reentrega())

    def parar(self) -> None:
        if self._tarefa:
            self._tarefa.cancel()
