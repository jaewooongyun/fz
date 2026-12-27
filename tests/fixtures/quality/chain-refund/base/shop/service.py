RATE_PERCENT = 3


def points_for(amount):
    return amount * RATE_PERCENT // 100


def pay(ledger, request_id, order_id, amount):
    done = ledger.find(request_id)
    if done:
        return done
    if amount <= 0:
        raise ValueError("금액은 0보다 커야 한다")
    return ledger.append(request_id, order_id, "pay", amount, points_for(amount))


def balance(ledger):
    return sum(r["points"] for r in ledger.rows)
