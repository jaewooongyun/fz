"""재고 장부 — JSON 파일 하나에 상품별 수량과 주문별 예약을 둔다."""
import json
import os


class Refused(Exception):
    def __init__(self, code, why):
        super().__init__(why)
        self.code = code


class Store:
    def __init__(self, path):
        self.path = path
        self.data = {"items": {}}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                self.data = json.load(fh)
        self.orders = self.data.setdefault("orders", {})

    def save(self):
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, ensure_ascii=False, sort_keys=True)

    def add(self, sku, qty):
        self.data["items"][sku] = self.on_hand(sku) + qty

    def on_hand(self, sku):
        return self.data["items"].get(sku, 0)

    def expire(self, now):
        for o in self.orders.values():
            if o["state"] == "held" and o["until"] is not None and now >= o["until"]:
                o["state"] = "released"

    def reserved(self, sku):
        return sum(o["qty"] for o in self.orders.values() if o["sku"] == sku and o["state"] == "held")

    def available(self, sku):
        return self.on_hand(sku) - self.reserved(sku)

    def reserve(self, order, sku, qty, now, ttl):
        cur = self.orders.get(order)
        if cur and cur["state"] != "released":
            if (cur["sku"], cur["qty"]) == (sku, qty):
                return
            raise Refused(4, "같은 주문의 다른 요청")
        if qty > self.available(sku):
            raise Refused(3, "재고 부족")
        self.orders[order] = {"sku": sku, "qty": qty, "state": "held", "until": None if ttl is None else now + ttl}

    def release(self, order):
        cur = self.orders.get(order)
        if cur and cur["state"] == "shipped":
            raise Refused(4, "확정한 주문")
        if cur:
            cur["state"] = "released"

    def ship(self, order):
        cur = self.orders.get(order)
        if cur is None or cur["state"] == "released":
            raise Refused(5, "풀린 예약")
        if cur["state"] == "held":
            self.data["items"][cur["sku"]] -= cur["qty"]
            cur["state"] = "shipped"

    def report(self):
        return [{"sku": s, "on_hand": self.on_hand(s), "reserved": self.reserved(s), "available": self.available(s)}
                for s in sorted(self.data["items"])]
