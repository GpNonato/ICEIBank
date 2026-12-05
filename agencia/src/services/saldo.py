def saldo_disponivel(conta: dict) -> float:
    """Saldo que realmente pode ser gasto agora: o saldo menos o que está
    reservado por transações distribuídas que ainda não terminaram."""
    return conta["saldo"] - conta.get("reservado", 0)
