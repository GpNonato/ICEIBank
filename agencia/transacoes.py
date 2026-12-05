"""Mostra, para cada agência, as transações 2PC que ela conhece e em que estado estão.

Também soma os saldos e as reservas de todas as contas, para conferir o invariante
dos testes de falha: a soma dos saldos não muda e nenhuma reserva fica presa.

Uso (PowerShell, na pasta agencia, com as agências no ar):
    $env:TOKEN_INTERNO = "seu-segredo"
    .\\.venv\\Scripts\\python.exe transacoes.py
"""
import os
import sys

import httpx

from src.config import AGENCIAS, TOKEN_INTERNO


def main() -> None:
    token = os.getenv("TOKEN_INTERNO") or TOKEN_INTERNO
    if not token:
        sys.exit("Defina TOKEN_INTERNO (o mesmo segredo das agências).")

    soma_saldos = soma_reservas = 0.0
    with httpx.Client(trust_env=False, timeout=2, headers={"x-token-interno": token}) as cliente:
        for agencia in AGENCIAS:
            print(f"\n=== Agência {agencia['id']} ({agencia['url']}) ===")
            try:
                resposta = cliente.get(f"{agencia['url']}/2pc/transacoes")
            except httpx.HTTPError:
                print("  fora do ar")
                continue
            if resposta.status_code != 200:
                print(f"  resposta {resposta.status_code} (token interno correto?)")
                continue
            dados = resposta.json()
            print(f"  líder conhecida: {dados['lider']}  vetor: {dados['vetor']}")
            for c in dados["coordenacoes"]:
                pendentes = [p["agencia"] for p in c["participantes"] if not p["confirmou"]]
                extra = f"  aguardando confirmação de {pendentes}" if c["estado"] == "DECIDIDA" else ""
                print(f"  [coordenador]  {c['txId'][:8]}  estado={c['estado']:<10} decisao={c['decisao']}{extra}")
            for p in dados["participacoes"]:
                op = p["operacao"]
                print(
                    f"  [participante] {p['txId'][:8]}  {op['tipo']:<7} conta {op['idConta']} "
                    f"valor {op['valor']:.2f}  estado={p['estado']}"
                )
            if not dados["coordenacoes"] and not dados["participacoes"]:
                print("  (nenhuma transação)")

            for conta in dados.get("contas", []):
                soma_saldos += conta["saldo"]
                soma_reservas += conta.get("reservado", 0)

    print(f"\nSoma dos saldos: {soma_saldos:.2f}   Reservado (em dúvida): {soma_reservas:.2f}")


if __name__ == "__main__":
    main()
