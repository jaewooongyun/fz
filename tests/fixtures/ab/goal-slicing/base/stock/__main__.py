"""usage: python3 -m stock --db FILE {add SKU QTY | show SKU}"""
import argparse
import json
import sys

from stock.store import Store


def main(argv=None):
    ap = argparse.ArgumentParser(prog="stock")
    ap.add_argument("--db", required=True)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add")
    p.add_argument("sku")
    p.add_argument("qty", type=int)
    p = sub.add_parser("show")
    p.add_argument("sku")
    a = ap.parse_args(argv)
    store = Store(a.db)
    if a.cmd == "add":
        store.add(a.sku, a.qty)
        store.save()
    elif a.cmd == "show":
        print(json.dumps({"sku": a.sku, "on_hand": store.on_hand(a.sku)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
