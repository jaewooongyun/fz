"""재고 장부 — JSON 파일 하나에 상품별 수량을 둔다."""
import json
import os


class Store:
    def __init__(self, path):
        self.path = path
        self.data = {"items": {}}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                self.data = json.load(fh)

    def save(self):
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, ensure_ascii=False, sort_keys=True)

    def add(self, sku, qty):
        self.data["items"][sku] = self.on_hand(sku) + qty

    def on_hand(self, sku):
        return self.data["items"].get(sku, 0)
