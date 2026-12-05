import json
from datetime import datetime, timezone
from threading import Lock

from ..config import DATA_DIR


class RegistroEventos:
    def __init__(self, nome_agencia: str) -> None:
        self.nome_agencia = nome_agencia
        # Em containers, DATA_DIR é o volume: os logs sobrevivem a um reinício.
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.caminho_arquivo = DATA_DIR / f"eventos-{nome_agencia}.jsonl"
        self._lock = Lock()

    def registrar(self, tipo: str, timestamp_vetorial: list[int], detalhes: dict) -> dict:
        evento = {
            "agencia": self.nome_agencia,
            "tipo": tipo,
            "timestampVetorial": timestamp_vetorial,
            "horaParede": datetime.now(timezone.utc).isoformat(),
            "detalhes": detalhes,
        }
        with self._lock:
            with self.caminho_arquivo.open("a", encoding="utf-8") as arquivo:
                arquivo.write(json.dumps(evento, ensure_ascii=False) + "\n")
        print(f"[Vetor {timestamp_vetorial}] {tipo} {detalhes}", flush=True)
        return evento

    def listar_por_conta(self, id_conta: int) -> list[dict]:
        if not self.caminho_arquivo.exists():
            return []
        eventos = []
        with self._lock:
            linhas = self.caminho_arquivo.read_text(encoding="utf-8").splitlines()
        for linha in linhas:
            try:
                evento = json.loads(linha)
            except json.JSONDecodeError:
                continue
            detalhes = evento.get("detalhes", {})
            ids = {
                detalhes.get("id"),
                detalhes.get("idOrigem"),
                detalhes.get("idDestino"),
                detalhes.get("idConta"),
            }
            if id_conta in ids:
                eventos.append(evento)
        return eventos
