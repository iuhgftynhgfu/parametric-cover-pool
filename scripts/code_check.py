"""Compare on-chain contract code with the local source file.

Usage: python3 code_check.py <contractAddress> <localContractPath>
Uses gen_getContractCode (base64 result) on Studio Next.
"""
import base64
import hashlib
import sys

from web3 import Web3

RPC = "https://studio-next.genlayer.com/api"
ADDR = sys.argv[1]
LOCAL = sys.argv[2]

w3 = Web3(Web3.HTTPProvider(RPC))
result = w3.manager.request_blocking("gen_getContractCode", [ADDR])
code = base64.b64decode(result)
local = open(LOCAL, "rb").read()
print("on-chain bytes:", len(code), "sha256:", hashlib.sha256(code).hexdigest())
print("local bytes:   ", len(local), "sha256:", hashlib.sha256(local).hexdigest())
print("IDENTICAL" if code == local else "DIFFERENT")
sys.exit(0 if code == local else 1)
