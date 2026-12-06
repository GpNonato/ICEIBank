import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request, Security
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import (
    AGENCIAS,
    BULLY_HEARTBEAT_MS,
    BULLY_TIMEOUT_MS,
    NUMERO_AGENCIAS,
    TOKEN_INTERNO,
    obter_agencia,
)
from .routes import router
from .services import authService, mensageria
from .services.alertas import verificar_saldo_baixo
from .services.armazenamento import EstadoDuravel
from .services.bullyService import ServicoBully
from .services.coordenador import Coordenador
from .services.eventosNuvem import EventosNuvem
from .services.participante import Participante
from .services.eventLog import RegistroEventos
from .services.vectorClock import RelogioVetorial


id_agencia = int(os.getenv("AGENCIA_ID", "0"))
agencia_config = obter_agencia(id_agencia)
if agencia_config is None:
    raise RuntimeError(f"Agência {id_agencia} não configurada em config.py")
if not TOKEN_INTERNO:
    print("Defina TOKEN_INTERNO (segredo compartilhado entre as agências).", file=sys.stderr)
    sys.exit(1)


class RespostaJSON(JSONResponse):
    # Declara o charset para clientes como o Invoke-RestMethod do PowerShell 5.1,
    # que sem ele decodificam a resposta como ISO-8859-1 e quebram os acentos.
    media_type = "application/json; charset=utf-8"


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    # Desde o Sprint 4 as transferências entre agências usam 2PC (HTTP síncrono entre
    # as agências), não mais o crédito assíncrono pelo RabbitMQ. O broker continua
    # opcional, só para os alertas de saldo baixo e a auditoria.
    yield
    app.state.bully.parar()
    app.state.participante.parar()
    app.state.coordenador.parar()
    await mensageria.fechar()


app = FastAPI(
    title=f"ICEIBank - Agência {id_agencia}",
    lifespan=ciclo_de_vida,
    default_response_class=RespostaJSON,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.state.id_agencia = id_agencia
app.state.relogio = RelogioVetorial(id_agencia, NUMERO_AGENCIAS)
app.state.registro = RegistroEventos(f"agencia-{id_agencia}")
# Contas, reservas e transações vivem em disco (gravação atômica). app.state.contas
# é o mesmo dicionário de duravel.contas: toda mudança de saldo chama duravel.salvar().
app.state.duravel = EstadoDuravel(id_agencia)
app.state.contas = app.state.duravel.contas
app.state.bully = ServicoBully(id_agencia, app.state.relogio, app.state.registro)
app.state.participante = Participante(
    id_agencia, app.state.relogio, app.state.registro, app.state.duravel,
    # Débito aplicado pelo COMMIT: dispara o alerta de saldo baixo (Sprint 2) sem
    # segurar a resposta do participante.
    ao_debitar=lambda conta: asyncio.get_running_loop().create_task(verificar_saldo_baixo(app.state, conta)),
)
# Nuvem local (Parte F): publica o resultado de cada transferência no SNS, fora do
# caminho crítico. Sem SNS_TOPIC_ARN, não faz nada.
app.state.eventos_nuvem = EventosNuvem(id_agencia, app.state.relogio, app.state.registro)
app.state.coordenador = Coordenador(
    id_agencia, app.state.relogio, app.state.registro, app.state.duravel, app.state.eventos_nuvem,
)

# Recuperação ANTES de aceitar requisições: decide o destino das transações que esta
# agência coordenava quando caiu (aborto presumido para as que não tinham decisão).
app.state.coordenador.recuperar()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        f"http://{host}:{agencia['url'].rsplit(':', 1)[1]}"
        for agencia in AGENCIAS
        for host in ("localhost", "127.0.0.1")
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


def esquema_openapi() -> dict:
    esquema = app.openapi()
    esquema["servers"] = [{"url": agencia_config["url"]}]
    return esquema


@app.get(
    "/openapi.json",
    include_in_schema=False,
    dependencies=[Depends(authService.validar_token_usuario)],
)
async def obter_openapi():
    return RespostaJSON(esquema_openapi())


@app.get("/docs", include_in_schema=False, response_class=HTMLResponse)
async def obter_documentacao(
    credenciais=Security(authService.esquema_bearer),
):
    await authService.validar_token_usuario(credenciais)
    token = json.dumps(credenciais.credentials)
    esquema = json.dumps(esquema_openapi(), ensure_ascii=False)
    titulo = json.dumps(f"ICEIBank - Agência {id_agencia} - Swagger UI")
    return HTMLResponse(
        f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<title>{json.loads(titulo)}</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css">
</head>
<body>
<div id="swagger-ui"></div>
<script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
<script>
SwaggerUIBundle({{
  spec: {esquema},
  dom_id: '#swagger-ui',
  deepLinking: true,
  requestInterceptor: function (requisicao) {{
    requisicao.headers.Authorization = 'Bearer ' + {token};
    return requisicao;
  }}
}})
</script>
</body>
</html>"""
    )


@app.exception_handler(HTTPException)
async def tratar_erro_http(_request: Request, erro: HTTPException):
    return RespostaJSON(
        status_code=erro.status_code,
        content={"erro": erro.detail},
        headers=erro.headers,
    )


PASTA_FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
if PASTA_FRONTEND.is_dir():
    app.mount("/", StaticFiles(directory=PASTA_FRONTEND, html=True), name="frontend")


class ServidorAgencia(uvicorn.Server):
    async def startup(self, sockets=None) -> None:
        await super().startup(sockets=sockets)
        if self.should_exit:
            return
        # Transações em que esta agência votou SIM e não sabe o desfecho: pergunta
        # ao coordenador periodicamente até descobrir.
        app.state.participante.iniciar_resolucao()
        # Decisões já gravadas que algum participante ainda não confirmou.
        app.state.coordenador.iniciar_reentrega()
        # A agência já aceita conexões: dispara a própria eleição para descobrir
        # (ou estabelecer) quem é a líder.
        app.state.bully.iniciar()
        # Verifica periodicamente se a líder continua respondendo.
        app.state.bully.iniciar_heartbeat()
        print(
            f"[Bully] heartbeat a cada {BULLY_HEARTBEAT_MS} ms, timeout de {BULLY_TIMEOUT_MS} ms",
            flush=True,
        )


if __name__ == "__main__":
    porta = int(agencia_config["url"].rsplit(":", 1)[1])
    print(f"[Agência {id_agencia}] iniciando na porta {porta}", flush=True)
    ServidorAgencia(uvicorn.Config(app, host="0.0.0.0", port=porta)).run()
