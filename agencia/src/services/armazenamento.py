import json
import os
from threading import Lock

from ..config import DATA_DIR


class EstadoDuravel:
    """Tudo que precisa sobreviver a uma queda, em UM único arquivo por agência.

    Contas (com o valor reservado), o estado das transações distribuídas (como
    coordenadora e como participante) e os resultados já entregues de operações
    idempotentes ficam juntos. Assim, uma mudança de saldo e a mudança do estado
    da transação são gravadas juntas, ou nenhuma das duas é.

    A gravação é atômica: escreve num arquivo temporário, força a gravação em
    disco (fsync) e só então troca o nome para o definitivo (os.replace é atômico).
    """

    def __init__(self, id_agencia: int) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.caminho = DATA_DIR / f"estado-agencia-{id_agencia}.json"
        self.contas: dict[int, dict] = {}
        self.coordenacoes: dict[str, dict] = {}
        self.participacoes: dict[str, dict] = {}
        self.sincronizacoes: dict[str, dict] = {}
        self._lock = Lock()
        self.carregar()

    def carregar(self) -> None:
        if not self.caminho.exists():
            return
        dados = json.loads(self.caminho.read_text(encoding="utf-8"))
        # O JSON só tem chaves texto: as contas são gravadas como pares [id, conta].
        self.contas = {int(id_conta): conta for id_conta, conta in dados.get("contas", [])}
        self.coordenacoes = dados.get("coordenacoes", {})
        self.participacoes = dados.get("participacoes", {})
        self.sincronizacoes = dados.get("sincronizacoes", {})

    def salvar(self) -> None:
        dados = {
            "contas": [[id_conta, conta] for id_conta, conta in self.contas.items()],
            "coordenacoes": self.coordenacoes,
            "participacoes": self.participacoes,
            "sincronizacoes": self.sincronizacoes,
        }
        temporario = self.caminho.with_name(self.caminho.name + ".tmp")
        with self._lock:
            with temporario.open("w", encoding="utf-8") as arquivo:
                arquivo.write(json.dumps(dados, ensure_ascii=False))
                arquivo.flush()
                os.fsync(arquivo.fileno())
            os.replace(temporario, self.caminho)
