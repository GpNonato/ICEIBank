import httpx

from ..config import TOKEN_INTERNO


def cliente_interno(timeout: float) -> httpx.AsyncClient:
    """Cliente HTTP para falar com as OUTRAS agências nas rotas internas (Bully e 2PC).

    Já anexa o token compartilhado em todas as requisições.
    """
    return httpx.AsyncClient(
        trust_env=False,
        timeout=timeout,
        headers={"x-token-interno": TOKEN_INTERNO},
    )
