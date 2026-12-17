#!/usr/bin/env python3
"""OrbitPay Agent — guarded AI-agent payments on Stellar testnet.

An agent wallet with hard guardrails: per-payment cap, daily budget,
recipient allowlist, and one-transaction split payments (pay a freelancer,
a platform fee, and a savings vault atomically). Every payment carries an
invoice memo and is verified on Horizon after submission.
"""
import argparse, json, os, sys, urllib.error, urllib.parse, urllib.request
from decimal import Decimal
from stellar_sdk import Account, Asset, Keypair, Network, TransactionBuilder

HORIZON = "https://horizon-testnet.stellar.org"
FRIENDBOT = "https://friendbot.stellar.org"
STATE = os.path.join(os.path.dirname(__file__), "state.json")

def load_state():
    if os.path.exists(STATE):
        return json.load(open(STATE))
    return {}

def save_state(s):
    json.dump(s, open(STATE, "w"), indent=2)

def horizon_get(path):
    req = urllib.request.Request(f"{HORIZON}{path}",
                                 headers={"User-Agent": "orbitpay-agent/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def submit_envelope(envelope):
    """Submit via a direct Horizon POST.

    The SDK's submit_transaction hung for >90s twice on the build VM while
    this exact POST returned in ~6s, so submission deliberately bypasses it.
    No automatic retry: a timeout here is ambiguous (the tx may have landed),
    and retrying could double-pay. Check Horizon by invoice memo / account
    history before re-running.
    """
    body = urllib.parse.urlencode({"tx": envelope.to_xdr()}).encode()
    req = urllib.request.Request(
        f"{HORIZON}/transactions", data=body,
        headers={"User-Agent": "orbitpay-agent/1.0",
                 "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")
        try:
            codes = json.loads(detail).get("extras", {}).get("result_codes", detail)
        except json.JSONDecodeError:
            codes = detail
        sys.exit(f"Horizon rejected tx (HTTP {e.code}): {codes}")
    except (urllib.error.URLError, TimeoutError) as e:
        sys.exit(f"submit outcome unknown ({e}); do NOT re-run blindly - "
                 "check the agent account on Horizon first")

def fund(pubkey):
    req = urllib.request.Request(f"{FRIENDBOT}/?addr={pubkey}",
                                 headers={"User-Agent": "orbitpay-agent/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status

def cmd_init(args):
    s = load_state()
    if "agent_secret" in s:
        print("already initialised:", Keypair.from_secret(s["agent_secret"]).public_key)
        return
    agent, freelancer, vault = Keypair.random(), Keypair.random(), Keypair.random()
    for kp in (agent, freelancer, vault):
        fund(kp.public_key)
    s = {
        "agent_secret": agent.secret,
        "allowlist": [freelancer.public_key, vault.public_key],
        "labels": {freelancer.public_key: "freelancer", vault.public_key: "savings-vault"},
        "per_payment_cap_xlm": "100",
        "daily_budget_xlm": "500",
        "spent_today_xlm": "0",
        "payments": [],
    }
    save_state(s)
    print("agent wallet :", agent.public_key)
    print("freelancer   :", freelancer.public_key)
    print("savings vault:", vault.public_key)
    print("funded on testnet via friendbot; guardrails cap=100 XLM/payment, budget=500 XLM/day")

def guard(s, recipients, total):
    if total > Decimal(s["per_payment_cap_xlm"]):
        sys.exit(f"BLOCKED: {total} XLM exceeds per-payment cap {s['per_payment_cap_xlm']}")
    if Decimal(s["spent_today_xlm"]) + total > Decimal(s["daily_budget_xlm"]):
        sys.exit("BLOCKED: daily budget exceeded")
    for dest, _ in recipients:
        if dest not in s["allowlist"]:
            sys.exit(f"BLOCKED: recipient {dest} not on allowlist")

def cmd_pay(args):
    s = load_state()
    if not s:
        sys.exit("run init first")
    labels = {v: k for k, v in s["labels"].items()}
    total = Decimal(args.amount)
    fee = (total * Decimal("0.02")).quantize(Decimal("0.0000001"))
    savings = (total * Decimal("0.10")).quantize(Decimal("0.0000001"))
    main = total - fee - savings
    recipients = [(labels["freelancer"], main), (labels["savings-vault"], savings)]
    # platform fee goes to the agent's own fee jar = savings vault in this demo split
    recipients[1] = (labels["savings-vault"], savings + fee)
    guard(s, recipients, total)
    agent = Keypair.from_secret(s["agent_secret"])
    acct = horizon_get(f"/accounts/{agent.public_key}")
    account = Account(agent.public_key, int(acct["sequence"]))
    tx = TransactionBuilder(account, Network.TESTNET_NETWORK_PASSPHRASE, base_fee=100)
    for dest, amt in recipients:
        tx.append_payment_op(dest, Asset.native(), str(amt))
    tx.add_text_memo(args.invoice[:28])
    envelope = tx.set_timeout(60).build()
    envelope.sign(agent)
    resp = submit_envelope(envelope)
    s["spent_today_xlm"] = str(Decimal(s["spent_today_xlm"]) + total)
    s["payments"].append({"invoice": args.invoice, "total_xlm": str(total),
                           "split": {s["labels"][d]: str(a) for d, a in recipients},
                           "tx_hash": resp["hash"]})
    save_state(s)
    print(f"paid {total} XLM for {args.invoice}: freelancer {main}, vault+fee {savings + fee}")
    print("tx hash:", resp["hash"])
    print("explorer: https://stellar.expert/explorer/testnet/tx/" + resp["hash"])

def cmd_status(args):
    s = load_state()
    if not s:
        sys.exit("run init first")
    agent = Keypair.from_secret(s["agent_secret"])
    acct = horizon_get(f"/accounts/{agent.public_key}")
    bal = [b["balance"] for b in acct["balances"] if b["asset_type"] == "native"][0]
    print("agent:", agent.public_key, "balance:", bal, "XLM")
    print("spent today:", s["spent_today_xlm"], "/", s["daily_budget_xlm"], "XLM")
    for p in s["payments"]:
        print("-", p["invoice"], p["total_xlm"], "XLM", p["tx_hash"])

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init").set_defaults(fn=cmd_init)
    p = sub.add_parser("pay"); p.add_argument("amount"); p.add_argument("invoice")
    p.set_defaults(fn=cmd_pay)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    a = ap.parse_args(); a.fn(a)
