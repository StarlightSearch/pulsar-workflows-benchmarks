#!/usr/bin/env python3
"""Retail store tools, ported from tau2-bench (MIT, Sierra Research).

Usage:
  python3 retail.py <tool> '<json arguments>'
  python3 retail.py finish            # writes /workspace/out/output.json

The store database starts from /workspace/inputs/db.json.gz and lives
in /workspace/work/db.json for the rest of the run. Every write tool call is
logged, and `finish` reports the final database hash, as tau2-bench grades it.
"""
import gzip
import hashlib
import json
import os
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SEED_CANDIDATES = [
    os.environ.get("RETAIL_SEED", ""),
    "/workspace/inputs/db.json.gz",
    os.path.join(HERE, "..", "data", "db.json.gz"),
]
WORK = os.environ.get("RETAIL_WORK", "/workspace/work")
OUT = os.environ.get("RETAIL_OUT", "/workspace/out")
DB_PATH = os.path.join(WORK, "db.json")
LOG_PATH = os.path.join(WORK, "calls.jsonl")
REPLY_PATH = os.path.join(WORK, "reply.md")

WRITE_TOOLS = {
    "cancel_pending_order",
    "exchange_delivered_order_items",
    "modify_pending_order_address",
    "modify_pending_order_items",
    "modify_pending_order_payment",
    "modify_user_address",
    "return_delivered_order_items",
}


class ToolError(Exception):
    pass


def db_hash(db):
    return hashlib.sha256(
        json.dumps(db, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def load_seed():
    for path in SEED_CANDIDATES:
        if path and os.path.exists(path):
            with gzip.open(path, "rt") as f:
                return json.load(f)
    raise SystemExit("Store database not found: attach db.json.gz as an input file.")


def fold(text):
    d = unicodedata.normalize("NFD", text.strip())
    return "".join(c for c in d if not unicodedata.combining(c)).casefold()


class Store:
    def __init__(self, db):
        self.db = db

    # helpers
    def _order(self, order_id):
        if order_id not in self.db["orders"]:
            raise ToolError("Order not found")
        return self.db["orders"][order_id]

    def _user(self, user_id):
        if user_id not in self.db["users"]:
            raise ToolError("User not found")
        return self.db["users"][user_id]

    def _product(self, product_id):
        if product_id not in self.db["products"]:
            raise ToolError("Product not found")
        return self.db["products"][product_id]

    def _variant(self, product_id, variant_id):
        p = self._product(product_id)
        if variant_id not in p["variants"]:
            raise ToolError("Variant not found")
        return p["variants"][variant_id]

    def _pm(self, user_id, pm_id):
        u = self._user(user_id)
        if pm_id not in u["payment_methods"]:
            raise ToolError("Payment method not found")
        return u["payment_methods"][pm_id]

    @staticmethod
    def _gift(pm):
        return pm.get("source") == "gift_card"

    @staticmethod
    def _addr(address1, address2, city, state, country, zip):
        return {"address1": address1, "address2": address2, "city": city,
                "country": country, "state": state, "zip": zip}

    # read tools
    def find_user_id_by_email(self, email):
        m = [uid for uid, u in self.db["users"].items() if fold(u["email"]) == fold(email)]
        if len(m) == 1:
            return m[0]
        raise ToolError("User lookup is ambiguous" if m else "User not found")

    def find_user_id_by_name_zip(self, first_name, last_name, zip):
        m = [uid for uid, u in self.db["users"].items()
             if fold(u["name"]["first_name"]) == fold(first_name)
             and fold(u["name"]["last_name"]) == fold(last_name)
             and u["address"]["zip"] == zip]
        if len(m) == 1:
            return m[0]
        raise ToolError("User lookup is ambiguous" if m else "User not found")

    def get_user_details(self, user_id):
        return self._user(user_id)

    def get_order_details(self, order_id):
        return self._order(order_id)

    def get_product_details(self, product_id):
        return self._product(product_id)

    def get_item_details(self, item_id):
        for p in self.db["products"].values():
            if item_id in p["variants"]:
                return p["variants"][item_id]
        raise ToolError("Item not found")

    def list_all_product_types(self):
        return {p["name"]: p["product_id"] for p in self.db["products"].values()}

    def calculate(self, expression):
        if not all(c in "0123456789+-*/(). " for c in expression):
            raise ToolError("Invalid characters in expression")
        return str(round(float(eval(expression, {"__builtins__": None}, {})), 2))

    def transfer_to_human_agents(self, summary):
        return "Transfer successful"

    # write tools
    def cancel_pending_order(self, order_id, reason):
        o = self._order(order_id)
        if o["status"] != "pending":
            raise ToolError("Non-pending order cannot be cancelled")
        if reason not in {"no longer needed", "ordered by mistake"}:
            raise ToolError("Invalid reason")
        refunds = []
        for pay in o["payment_history"]:
            refunds.append({"transaction_type": "refund", "amount": pay["amount"],
                            "payment_method_id": pay["payment_method_id"]})
            pm = self._pm(o["user_id"], pay["payment_method_id"])
            if self._gift(pm):
                pm["balance"] = round(pm["balance"] + pay["amount"], 2)
        o["status"] = "cancelled"
        o["cancel_reason"] = reason
        o["payment_history"].extend(refunds)
        return o

    def _check_items(self, o, item_ids, msg):
        all_ids = [i["item_id"] for i in o["items"]]
        for iid in item_ids:
            if item_ids.count(iid) > all_ids.count(iid):
                raise ToolError(msg(iid))

    def exchange_delivered_order_items(self, order_id, item_ids, new_item_ids, payment_method_id):
        o = self._order(order_id)
        if o["status"] != "delivered":
            raise ToolError("Non-delivered order cannot be exchanged")
        self._check_items(o, item_ids, lambda i: f"Number of {i} not found.")
        if len(item_ids) != len(new_item_ids):
            raise ToolError("The number of items to be exchanged should match.")
        diff = 0
        for iid, nid in zip(item_ids, new_item_ids):
            item = next((i for i in o["items"] if i["item_id"] == iid), None)
            if item is None:
                raise ToolError(f"Item {iid} not found")
            v = self._variant(item["product_id"], nid)
            if not v["available"]:
                raise ToolError(f"New item {nid} not found or available")
            diff += v["price"] - item["price"]
        diff = round(diff, 2)
        pm = self._pm(o["user_id"], payment_method_id)
        if self._gift(pm) and pm["balance"] < diff:
            raise ToolError("Insufficient gift card balance to pay for the price difference")
        o["status"] = "exchange requested"
        o["exchange_items"] = sorted(item_ids)
        o["exchange_new_items"] = sorted(new_item_ids)
        o["exchange_payment_method_id"] = payment_method_id
        o["exchange_price_difference"] = diff
        return o

    def modify_pending_order_address(self, order_id, address1, address2, city, state, country, zip):
        o = self._order(order_id)
        if "pending" not in o["status"]:
            raise ToolError("Non-pending order cannot be modified")
        o["address"] = self._addr(address1, address2, city, state, country, zip)
        return o

    def modify_pending_order_items(self, order_id, item_ids, new_item_ids, payment_method_id):
        o = self._order(order_id)
        if o["status"] != "pending":
            raise ToolError("Non-pending order cannot be modified")
        self._check_items(o, item_ids, lambda i: f"{i} not found")
        if len(item_ids) != len(new_item_ids):
            raise ToolError("The number of items to be exchanged should match")
        diff = 0
        v = None
        for iid, nid in zip(item_ids, new_item_ids):
            if iid == nid:
                raise ToolError("The new item id should be different from the old item id")
            item = next((i for i in o["items"] if i["item_id"] == iid), None)
            if item is None:
                raise ToolError(f"Item {iid} not found")
            v = self._variant(item["product_id"], nid)
            if not v["available"]:
                raise ToolError(f"New item {nid} not found or available")
            diff += v["price"] - item["price"]
        pm = self._pm(o["user_id"], payment_method_id)
        if self._gift(pm) and pm["balance"] < diff:
            raise ToolError("Insufficient gift card balance to pay for the new item")
        o["payment_history"].append({
            "transaction_type": "payment" if diff > 0 else "refund",
            "amount": abs(diff), "payment_method_id": payment_method_id})
        if self._gift(pm):
            pm["balance"] = round(pm["balance"] - diff, 2)
        # Same as upstream: every modified item takes the last variant's price and options.
        for iid, nid in zip(item_ids, new_item_ids):
            item = next((i for i in o["items"] if i["item_id"] == iid), None)
            if item is None:
                raise ToolError(f"Item {iid} not found")
            item["item_id"] = nid
            item["price"] = v["price"]
            item["options"] = v["options"]
        o["status"] = "pending (item modified)"
        return o

    def modify_pending_order_payment(self, order_id, payment_method_id):
        o = self._order(order_id)
        if "pending" not in o["status"]:
            raise ToolError("Non-pending order cannot be modified")
        pm = self._pm(o["user_id"], payment_method_id)
        ph = o["payment_history"]
        if len(ph) != 1 or ph[0]["transaction_type"] != "payment":
            raise ToolError("There should be exactly one payment for a pending order")
        if ph[0]["payment_method_id"] == payment_method_id:
            raise ToolError("The new payment method should be different from the current one")
        amount = ph[0]["amount"]
        if self._gift(pm) and pm["balance"] < amount:
            raise ToolError("Insufficient gift card balance to pay for the order")
        old_id = ph[0]["payment_method_id"]
        ph.extend([
            {"transaction_type": "payment", "amount": amount, "payment_method_id": payment_method_id},
            {"transaction_type": "refund", "amount": amount, "payment_method_id": old_id},
        ])
        if self._gift(pm):
            pm["balance"] = round(pm["balance"] - amount, 2)
        old = self._pm(o["user_id"], old_id)
        if self._gift(old):
            old["balance"] = round(old["balance"] + amount, 2)
        return o

    def modify_user_address(self, user_id, address1, address2, city, state, country, zip):
        u = self._user(user_id)
        u["address"] = self._addr(address1, address2, city, state, country, zip)
        return u

    def return_delivered_order_items(self, order_id, item_ids, payment_method_id):
        o = self._order(order_id)
        if o["status"] != "delivered":
            raise ToolError("Non-delivered order cannot be returned")
        pm = self._pm(o["user_id"], payment_method_id)
        if not self._gift(pm) and payment_method_id != o["payment_history"][0]["payment_method_id"]:
            raise ToolError("Payment method should be the original payment method")
        self._check_items(o, item_ids, lambda i: "Some item not found")
        o["status"] = "return requested"
        o["return_items"] = sorted(item_ids)
        o["return_payment_method_id"] = payment_method_id
        return o


TOOLS = {n for n in dir(Store) if not n.startswith("_")}


def call(store, name, args):
    """Run one tool against store. Returns (ok, result). Mutations stick only when ok."""
    if name not in TOOLS:
        raise ToolError(f"Unknown tool {name}")
    snapshot = json.dumps(store.db)
    try:
        return True, getattr(store, name)(**args)
    except TypeError as e:
        store.db = json.loads(snapshot)
        return False, f"Bad arguments: {e}"
    except ToolError as e:
        store.db = json.loads(snapshot)
        return False, str(e)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        print("Tools:", ", ".join(sorted(TOOLS)))
        sys.exit(2)
    os.makedirs(WORK, exist_ok=True)
    db = json.load(open(DB_PATH)) if os.path.exists(DB_PATH) else load_seed()
    name = sys.argv[1]

    if name == "finish":
        calls = [json.loads(l) for l in open(LOG_PATH)] if os.path.exists(LOG_PATH) else []
        reply = open(REPLY_PATH).read().strip() if os.path.exists(REPLY_PATH) else ""
        out = {
            "db_hash": db_hash(db),
            "writes": [{"tool": c["tool"], "arguments": c["arguments"]}
                       for c in calls if c["tool"] in WRITE_TOOLS and c["ok"]],
            "failed_calls": [{"tool": c["tool"], "error": c["result"]} for c in calls if not c["ok"]],
            "transferred_to_human": any(c["tool"] == "transfer_to_human_agents" and c["ok"] for c in calls),
            "tool_calls": len(calls),
            "customer_reply": reply,
        }
        os.makedirs(OUT, exist_ok=True)
        with open(os.path.join(OUT, "output.json"), "w") as f:
            json.dump(out, f, indent=2)
        print(json.dumps({k: out[k] for k in ("db_hash", "writes", "transferred_to_human")}, indent=2))
        return

    args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    store = Store(db)
    try:
        ok, result = call(store, name, args)
    except ToolError as e:
        ok, result = False, str(e)
    if ok and name in WRITE_TOOLS:
        with open(DB_PATH, "w") as f:
            json.dump(store.db, f)
    elif not os.path.exists(DB_PATH):
        with open(DB_PATH, "w") as f:
            json.dump(db, f)
    with open(LOG_PATH, "a") as f:
        f.write(json.dumps({"tool": name, "arguments": args, "ok": ok,
                            "result": result if not ok else None}) + "\n")
    print(json.dumps(result, indent=1) if ok else f"Error: {result}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
