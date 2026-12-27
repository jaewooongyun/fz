"""usage: python3 -m stock --db FILE {add SKU QTY | show SKU | reserve … | release … | ship … | report}"""
import argparse
import json
import sys
import time

from stock.store import Refused, Store


def main(argv=None):
    ap = argparse.ArgumentParser(prog="stock")
    ap.add_argument("--db", required=True)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add")
    p.add_argument("sku")
    p.add_argument("qty", type=int)
    p = sub.add_parser("show")
    p.add_argument("sku")
    new = {n: sub.add_parser(n) for n in ("reserve", "release", "ship", "report")}
    for p in new.values():
        p.add_argument("--now", type=int, default=None)
    new["reserve"].add_argument("sku")
    new["reserve"].add_argument("qty", type=int)
    new["reserve"].add_argument("--ttl", type=int, default=None)
    for n in ("reserve", "release", "ship"):
        new[n].add_argument("--order", required=True)
    a = ap.parse_args(argv)
    store = Store(a.db)
    if a.cmd == "show":
        print(json.dumps({"sku": a.sku, "on_hand": store.on_hand(a.sku)}, ensure_ascii=False))
        return 0
    if a.cmd == "add":
        store.add(a.sku, a.qty)
        store.save()
        return 0
    now = int(time.time()) if a.now is None else a.now
    store.expire(now)
    try:
        if a.cmd == "reserve":
            store.reserve(a.order, a.sku, a.qty, now, a.ttl)
        elif a.cmd == "release":
            store.release(a.order)
        elif a.cmd == "ship":
            store.ship(a.order)
        else:
            print(json.dumps(store.report(), ensure_ascii=False))
    except Refused as e:
        print(e, file=sys.stderr)
        return e.code
    store.save()
    return 0


if __name__ == "__main__":
    sys.exit(main())
