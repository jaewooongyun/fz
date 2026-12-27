from shop.service import RATE_PERCENT


def refund(ledger, request_id, order_id, amount):
    paid = sum(r["amount"] for r in ledger.of(order_id, "pay"))
    if amount <= 0 or amount > paid:
        raise ValueError("환불 금액이 잘못됐다")
    points = round(amount * RATE_PERCENT / 100)
    return ledger.append(request_id, order_id, "refund", amount, -points)
