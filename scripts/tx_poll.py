"""Poll a GenLayer Studio Next tx until it finalizes (or times out).

Usage: python3 tx_poll.py <txHash> <senderAddress> [timeoutSeconds]
Prints the sim transaction record (status, to_address, result) as JSON
on the last line, prefixed with ---TXSTATUS---.
"""
import json
import sys
import time

from web3 import Web3

RPC = "https://studio-next.genlayer.com/api"
TXHASH = sys.argv[1].lower()
SENDER = sys.argv[2]
TIMEOUT = int(sys.argv[3]) if len(sys.argv) > 3 else 600

w3 = Web3(Web3.HTTPProvider(RPC))
deadline = time.time() + TIMEOUT
last = None
while time.time() < deadline:
    try:
        txs = w3.manager.request_blocking(
            "sim_getTransactionsForAddress", [SENDER]
        )
    except Exception as exc:
        print("poll error:", str(exc)[:160], flush=True)
        time.sleep(10)
        continue
    match = None
    for tx in txs or []:
        h = str(tx.get("hash", "")).lower()
        if h == TXHASH or ("0x" + h) == TXHASH or h == TXHASH[2:]:
            match = tx
            break
    if match is None:
        print("tx not visible yet", flush=True)
        time.sleep(10)
        continue
    status = str(match.get("statusName") or match.get("status") or "")
    if status != last:
        print("status:", status, flush=True)
        last = status
    if status.upper() in ("FINALIZED", "ACCEPTED", "UNDETERMINED",
                           "CANCELED", "FAILED"):
        print("---TXSTATUS---")
        print(json.dumps(match, default=str))
        sys.exit(0 if status.upper() in ("FINALIZED", "ACCEPTED") else 2)
    time.sleep(10)
print("TIMEOUT waiting for finalization")
sys.exit(3)
