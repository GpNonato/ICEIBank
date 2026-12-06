from fastapi import APIRouter, Depends

from .controllers import (
    authController,
    bullyController,
    contasController,
    extrasController,
    protocoloController,
    transferenciasController,
)
from .services import authService

router = APIRouter()
protecao_usuario = [Depends(authService.validar_token_usuario)]
protecao_agencia = [Depends(authService.validar_token_agencia)]
# Rotas que só outras agências chamam (Bully e 2PC): segredo compartilhado no
# cabeçalho x-token-interno.
protecao_interna = [Depends(authService.validar_token_interno)]

router.add_api_route("/auth/login", authController.login, methods=["POST"])
# Público: o healthcheck do docker compose não tem token.
router.add_api_route("/saude", extrasController.consultar_saude, methods=["GET"])
router.add_api_route(
    "/status", extrasController.consultar_status,
    methods=["GET"], dependencies=protecao_usuario,
)
router.add_api_route(
    "/contas", contasController.criar_conta,
    methods=["POST"], status_code=201, dependencies=protecao_usuario,
)
router.add_api_route(
    "/contas/{id_conta}", contasController.consultar_saldo,
    methods=["GET"], dependencies=protecao_usuario,
)
router.add_api_route(
    "/contas/{id_conta}/depositar", contasController.depositar,
    methods=["POST"], dependencies=protecao_usuario,
)
router.add_api_route(
    "/contas/{id_conta}/sacar", contasController.sacar,
    methods=["POST"], dependencies=protecao_usuario,
)
router.add_api_route(
    "/contas/{id_conta}/sincronizar", contasController.sincronizar_operacao_pendente,
    methods=["POST"], dependencies=protecao_usuario,
)
router.add_api_route(
    "/transferencias", transferenciasController.transferir,
    methods=["POST"], dependencies=protecao_usuario,
)
router.add_api_route(
    "/transferencias/{id_operacao}", transferenciasController.consultar_transferencia,
    methods=["GET"], dependencies=protecao_usuario,
)
router.add_api_route(
    "/contas/{id_conta}/historico",
    extrasController.historico_conta,
    methods=["GET"],
    dependencies=protecao_usuario,
)
router.add_api_route(
    "/limites",
    extrasController.consultar_limites,
    methods=["GET"],
    dependencies=protecao_usuario,
)
router.add_api_route(
    "/extratos/consolidado/{nome_aluno}",
    extrasController.extrato_consolidado,
    methods=["GET"],
    dependencies=protecao_usuario,
)
router.add_api_route(
    "/interno/contas",
    extrasController.listar_contas_internas,
    methods=["GET"],
    dependencies=protecao_agencia,
)

# Eleição de líder (Bully): mensagens trocadas entre as agências (rotas internas).
router.add_api_route(
    "/bully/eleicao", bullyController.receber_eleicao,
    methods=["POST"], dependencies=protecao_interna,
)
router.add_api_route(
    "/bully/coordenador", bullyController.receber_coordenador,
    methods=["POST"], dependencies=protecao_interna,
)
# Continua público: o app Flutter consulta a líder sem conhecer o segredo interno.
router.add_api_route("/bully/lider", bullyController.consultar_lider, methods=["GET"])
router.add_api_route("/bully/historico", bullyController.consultar_historico, methods=["GET"])
# Two-Phase Commit (rotas internas): votação, decisão e estado das transações.
router.add_api_route(
    "/2pc/preparar", protocoloController.preparar,
    methods=["POST"], dependencies=protecao_interna,
)
router.add_api_route(
    "/2pc/decidir", protocoloController.decidir,
    methods=["POST"], dependencies=protecao_interna,
)
router.add_api_route(
    "/2pc/coordenar", transferenciasController.coordenar_a_requisicao,
    methods=["POST"], dependencies=protecao_interna,
)
router.add_api_route(
    "/2pc/status/{tx_id}", protocoloController.status,
    methods=["GET"], dependencies=protecao_interna,
)
router.add_api_route(
    "/2pc/transferencias/{id_operacao}", transferenciasController.consultar_transferencia_interna,
    methods=["GET"], dependencies=protecao_interna,
)
router.add_api_route(
    "/2pc/transacoes", protocoloController.transacoes,
    methods=["GET"], dependencies=protecao_interna,
)
# Eleição sob demanda: exige o token de usuário, pois é disparada pelo app.
router.add_api_route(
    "/bully/eleicao/forcar", bullyController.forcar_eleicao,
    methods=["POST"], dependencies=protecao_usuario,
)
