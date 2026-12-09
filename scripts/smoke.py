"""On-chain lifecycle for ParametricCoverPool (Studio Next, 61997).

Two complete insurance lifecycles against the Coinbase BTC/USD spot
source (the same source IC3 resolved from reliably):

  Lifecycle 1 (triggered payout): agent underwrites 0.18 GEN, creates
    policy P1 "BTC/USD below 3x spot" (coverage 0.12, premium 0.01),
    participant B buys cover, after expiry agent resolves -> payout.
  Lifecycle 2 (premium retained): participant B creates policy P2
    "BTC/USD above 3x spot" (coverage 0.04, premium 0.004), buys it,
    after expiry resolves -> not triggered, premium stays in pool.

Usage: python3 smoke.py <contractAddress> <phase: 1|2|3|4>
Phases 2 and 4 must run after the policy expiry printed by 1 and 3.
State (threshold, expiries, TX hashes) is kept in
/tmp/cover_pool_smoke.json. Test GEN only.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

from eth_account import Account
from web3 import Web3

RPC = "https://studio-next.genlayer.com/api"
CONTRACT = sys.argv[1]
PHASE = int(sys.argv[2])
SCRIPTS = "/home/hatch/workspace/genlayer/parametric-cover-pool/scripts"
STATE_PATH = "/tmp/cover_pool_smoke.json"
GEN = 10 ** 18

w3 = Web3(Web3.HTTPProvider(RPC))


def load_account(path):
    data = json.load(open(path))
    return Account.from_key(data.get("key") or data["privateKey"])


AGENT = load_account("/home/hatch/workspace/genlayer/agent-wallet.json")
AGENT_KEYFILE = "/home/hatch/workspace/genlayer/agent-wallet.json"
PART_B = load_account(
    "/home/hatch/workspace/genlayer/ic3-commit-reveal/scripts/.participant-b-key.json")
PART_B_KEYFILE = (
    "/home/hatch/workspace/genlayer/ic3-commit-reveal/scripts/.participant-b-key.json")


def load_state():
    if os.path.exists(STATE_PATH):
        return json.load(open(STATE_PATH))
    return {"contract": CONTRACT, "txs": {}}


def save_state(state):
    json.dump(state, open(STATE_PATH, "w"), indent=2)


def balance(addr):
    return w3.eth.get_balance(addr) / 1e18


def build(script, args):
    out = subprocess.run(
        ["node", script] + args, cwd=SCRIPTS,
        capture_output=True, text=True, timeout=180)
    if "---TX---" not in out.stdout:
        raise RuntimeError("build failed: " + out.stdout[-600:] + out.stderr[-600:])
    return json.loads(out.stdout.split("---TX---")[1].strip().splitlines()[0])


def broadcast(txj, keyfile, tag):
    txfile = "/tmp/cover_tx_%s.json" % tag
    outfile = "/tmp/cover_broadcast_%s.json" % tag
    json.dump(txj, open(txfile, "w"))
    env = dict(os.environ, DEPLOYER_KEYFILE=keyfile)
    out = subprocess.run(
        [sys.executable, "sign_broadcast.py", txfile, outfile],
        cwd=SCRIPTS, capture_output=True, text=True, timeout=300, env=env)
    print(out.stdout[-800:])
    if out.returncode != 0:
        raise RuntimeError("broadcast failed: " + out.stderr[-600:])
    return json.load(open(outfile))["txHash"]


def tx_record(txhash, sender):
    want = txhash.lower().replace("0x", "")
    txs = w3.manager.request_blocking("sim_getTransactionsForAddress", [sender])
    for tx in txs or []:
        h = str(tx.get("hash", "")).lower().replace("0x", "")
        if h == want:
            return tx
    return None


def wait_finalized(txhash, sender, timeout=900):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        rec = tx_record(txhash, sender)
        if rec is None:
            time.sleep(10)
            continue
        status = str(rec.get("statusName") or rec.get("status") or "")
        if status != last:
            print("  status:", status, flush=True)
            last = status
        if status.upper() == "FINALIZED":
            return rec
        if status.upper() in ("UNDETERMINED", "CANCELED", "FAILED"):
            raise RuntimeError("tx ended %s: %s" % (status, json.dumps(rec, default=str)[:800]))
        time.sleep(10)
    raise RuntimeError("timeout waiting for finalization of " + txhash)


def call(account, keyfile, fn, args, tag, value_wei=0):
    print("== %s %s %s value=%s" % (tag, fn, args, value_wei), flush=True)
    if value_wei > 0:
        txj = build("build_call_value.mjs",
                    [account.address, CONTRACT, fn, json.dumps(args), str(value_wei)])
    else:
        txj = build("build_call.mjs",
                    [account.address, CONTRACT, fn, json.dumps(args)])
    txhash = broadcast(txj, keyfile, tag)
    print("  tx:", txhash, flush=True)
    rec = wait_finalized(txhash, account.address)
    result = rec.get("result") or rec.get("data") or {}
    print("  finalized. result:", json.dumps(result, default=str)[:600], flush=True)
    return txhash, rec


def read(kind, arg=None):
    args = ["node", "verify.mjs", CONTRACT, kind] + ([arg] if arg else [])
    out = subprocess.run(args, cwd=SCRIPTS, capture_output=True, text=True, timeout=180)
    print(out.stdout[-2000:])
    if out.returncode != 0:
        print(out.stderr[-600:])
    return out.stdout


def btc_spot():
    req = urllib.request.Request(
        "https://api.coinbase.com/v2/prices/BTC-USD/spot",
        headers={"User-Agent": "Mozilla/5.0"})
    data = json.load(urllib.request.urlopen(req, timeout=30))
    return float(data["data"]["amount"])


def main():
    state = load_state()
    print("agent", AGENT.address, "GEN", balance(AGENT.address))
    print("partB", PART_B.address, "GEN", balance(PART_B.address))

    if PHASE == 1:
        spot = btc_spot()
        threshold = int(spot * 3) + 1
        print("BTC spot", spot, "-> threshold", threshold)
        state["spot_at_create"] = spot
        state["threshold"] = threshold
        dep_file = "/tmp/cover_broadcast_p1_deposit.json"
        if os.path.exists(dep_file) and "deposit" not in state["txs"]:
            # Deposit already broadcast+finalized in an earlier run.
            dep_tx = json.load(open(dep_file))["txHash"]
            print("deposit already done:", dep_tx)
            wait_finalized(dep_tx, AGENT.address)
            state["txs"]["deposit"] = dep_tx
        else:
            tx, _ = call(AGENT, AGENT_KEYFILE, "deposit", [], "p1_deposit",
                         value_wei=18 * GEN // 100)
            state["txs"]["deposit"] = tx
        expiry = int(time.time()) + 600
        state["p1_expiry"] = expiry
        tx, _ = call(AGENT, AGENT_KEYFILE, "create_policy", [
            "BTC-BELOW-3X-001",
            "BTC/USD spot below %d at expiry" % threshold,
            "https://api.coinbase.com/v2/prices/BTC-USD/spot",
            "the BTC/USD spot price amount in USD",
            "below", str(threshold), 0,
            str(12 * GEN // 100), str(GEN // 100), expiry,
        ], "p1_create")
        state["txs"]["p1_create"] = tx
        tx, _ = call(PART_B, PART_B_KEYFILE, "buy_cover",
                     ["BTC-BELOW-3X-001"], "p1_buy", value_wei=GEN // 100)
        state["txs"]["p1_buy"] = tx
        save_state(state)
        read("pool")
        read("policy", "BTC-BELOW-3X-001")
        print("P1 expiry (unix):", expiry, "wait until then +60s for phase 2")

    elif PHASE == 2:
        tx, rec = call(AGENT, AGENT_KEYFILE, "resolve",
                       ["BTC-BELOW-3X-001"], "p1_resolve")
        state["txs"]["p1_resolve"] = tx
        save_state(state)
        read("policy", "BTC-BELOW-3X-001")
        read("pool")
        print("agent GEN", balance(AGENT.address))
        print("partB GEN", balance(PART_B.address), "(expect +0.12 payout)")

    elif PHASE == 3:
        threshold = state["threshold"]
        expiry = int(time.time()) + 600
        state["p2_expiry"] = expiry
        tx, _ = call(PART_B, PART_B_KEYFILE, "create_policy", [
            "BTC-ABOVE-3X-001",
            "BTC/USD spot above %d at expiry" % threshold,
            "https://api.coinbase.com/v2/prices/BTC-USD/spot",
            "the BTC/USD spot price amount in USD",
            "above", str(threshold), 0,
            str(4 * GEN // 100), str(4 * GEN // 1000), expiry,
        ], "p2_create")
        state["txs"]["p2_create"] = tx
        tx, _ = call(PART_B, PART_B_KEYFILE, "buy_cover",
                     ["BTC-ABOVE-3X-001"], "p2_buy", value_wei=4 * GEN // 1000)
        state["txs"]["p2_buy"] = tx
        save_state(state)
        read("policy", "BTC-ABOVE-3X-001")
        print("P2 expiry (unix):", expiry, "wait until then +60s for phase 4")

    elif PHASE == 4:
        tx, rec = call(PART_B, PART_B_KEYFILE, "resolve",
                       ["BTC-ABOVE-3X-001"], "p2_resolve")
        state["txs"]["p2_resolve"] = tx
        save_state(state)
        read("policy", "BTC-ABOVE-3X-001")
        read("pool")
        read("underwriter", AGENT.address)
        print("agent GEN", balance(AGENT.address))
        print("partB GEN", balance(PART_B.address))
        print("ALL TXS:", json.dumps(state["txs"], indent=2))


if __name__ == "__main__":
    main()
