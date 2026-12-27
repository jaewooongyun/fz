class Ledger:
    def __init__(self):
        self.rows = []

    def append(self, request_id, order_id, kind, amount, points):
        row = {"request_id": request_id, "order_id": order_id, "kind": kind, "amount": amount, "points": points}
        self.rows.append(row)
        return row

    def find(self, request_id):
        return next((r for r in self.rows if r["request_id"] == request_id), None)

    def of(self, order_id, kind):
        return [r for r in self.rows if r["order_id"] == order_id and r["kind"] == kind]
