from pydantic import BaseModel


class CriarContaEntrada(BaseModel):
    id: int
    nomeAluno: str
    saldoInicial: float = 0


class ValorEntrada(BaseModel):
    valor: float


class TransferenciaEntrada(BaseModel):
    idOrigem: int
    idDestino: int
    valor: float
    idOperacao: str | None = None


class LoginEntrada(BaseModel):
    usuario: str
    senha: str


class SincronizacaoEntrada(BaseModel):
    tipo: str
    valor: float
    vetorConhecido: list[int]
    idDestino: int | None = None
    idOperacao: str | None = None


class EleicaoEntrada(BaseModel):
    origemId: int
    vetorEnvio: list[int]


class OperacaoParticipante(BaseModel):
    tipo: str  # DEBITO ou CREDITO
    idConta: int
    valor: float


class PrepararEntrada(BaseModel):
    txId: str
    operacao: OperacaoParticipante
    coordenador: int
    vetorEnvio: list[int] | None = None


class DecidirEntrada(BaseModel):
    txId: str
    decisao: str  # COMMIT ou ABORT
    vetorEnvio: list[int] | None = None


class CoordenadorEntrada(BaseModel):
    liderId: int
    vetorEnvio: list[int]
