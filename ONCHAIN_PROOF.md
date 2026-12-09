# On-chain proof — Parametric Cover Pool (Studio Next, chain 61997)

Contract: `0x2D88038E141A921776076DFe7d9369350014D539`
Explorer: https://explorer-studio-dev.genlayer.com/address/0x2D88038E141A921776076DFe7d9369350014D539

On-chain code verified byte-identical to `contracts/cover_pool_contract.py`
(29,378 bytes, sha256 `80c6e8f922b07505e8dd3b8d0f47e6ac54eef155bfdf31d8a1d298dc3b370559`,
via `scripts/code_check.py` / `gen_getContractCode`).

Actors: agent wallet `0x490E757cb683489c77342CB07e587F39EFd5a661`
(underwriter + policy 1 creator), participant B
`0x15d834BF3286e6c4BB4ecF96090B63532B20784B` (policyholder).
Source for both policies: Coinbase BTC/USD spot API
(`https://api.coinbase.com/v2/prices/BTC-USD/spot`) — the same source
the Commit-Reveal Forecast Resolver resolved from reliably. Spot at
policy creation: $50,148.83; threshold set to 3× spot = 150447
(scale 0), so the outcome is determined by a wide margin either way.

## Deploy

- TX: https://explorer-studio-dev.genlayer.com/tx/0xcfbec584b12353034c659c3f62310c584a627ea996d94e2683580866081e7dad
- Result: FINALIZED; `get_pool()` read back with default cap 10000 bp.

## Lifecycle 1 — triggered payout (BTC-BELOW-3X-001)

1. **Pool funded** — agent deposits 0.18 GEN, minted 0.18×10^18 shares (1:1 first deposit).
   TX: https://explorer-studio-dev.genlayer.com/tx/0xd764e235b0450bdf1de699474cbb53a3a1e889a29c8824ead5e58daed15fc2ae
2. **Policy created** — "BTC/USD spot below 150447 at expiry", coverage 0.12 GEN, premium 0.01 GEN, expiry unix 1796856008.
   TX: https://explorer-studio-dev.genlayer.com/tx/0xbc3c604f1f4f80ee6449cce678380a73ea79fca38f3b57fb502c8e68de2ccbb9
3. **Cover bought** — participant B pays the exact 0.01 GEN premium; pool balance 0.19 GEN, active coverage 0.12 GEN, solvency headroom 0.07 GEN.
   TX: https://explorer-studio-dev.genlayer.com/tx/0x5cefda44a8731df0f83a20f2f3072b13cc1f1b574cd442bfa4fe12a23f0e9023
4. **Resolved after expiry** — validators extracted BTC/USD 50281.82 (evidence stored on-chain), value_scaled 50281 < 150447 → triggered; payout 0.12 GEN emitted to the policyholder; pool balance 0.07 GEN, active coverage 0. Participant B balance rose by the payout (0.2998 → 0.4097 GEN across the lifecycle, net of its own fees/premium).
   TX: https://explorer-studio-dev.genlayer.com/tx/0x9b8f71b6dcd490f24f50817fb36b91a7a3e55c3822d29380a88995f049cda5f3

## Lifecycle 2 — premium retained (BTC-ABOVE-3X-001)

1. **Policy created** — participant B creates "BTC/USD spot above 150447 at expiry", coverage 0.04 GEN, premium 0.004 GEN, expiry unix 1796856802.
   TX: https://explorer-studio-dev.genlayer.com/tx/0x8db95d3ba87210935dcdffd7336cc4f4a302c5396f3528be2dd5639161a2055c
2. **Cover bought** — participant B pays 0.004 GEN; pool 0.074 GEN, active coverage 0.04 GEN.
   TX: https://explorer-studio-dev.genlayer.com/tx/0x1b86a7ee77c07fa54ae9e3e057c23d792b0def540d85c645a620e60ced49091f
3. **Resolved after expiry** — validators extracted BTC/USD 50402.225 (evidence stored on-chain), value_scaled 50402, not above 150447 → not triggered; payout 0; the 0.004 GEN premium stayed in the pool (pool 0.074 GEN = 0.07 + 0.004). The first resolve attempt ended UNDETERMINED (validators' extractions disagreed on the live price integer; no state changed) and the retry finalized — recorded here for honesty.
   - Undetermined attempt: https://explorer-studio-dev.genlayer.com/tx/0xc7ce461f5b7f6b79cf93296d34fc8966a47cae717c61697f6832d0ff702b453e
   - Finalized resolve: https://explorer-studio-dev.genlayer.com/tx/0xa9fa09a0adc82a826b7a632920dc6a999bc7fe959e48e5052a9660a5603c4623

## Underwriter withdrawal

Agent burns all 0.18×10^18 shares and redeems the remaining pool
balance 0.074 GEN (0.18 deposited + 0.014 premiums − 0.12 payout).
Agent balance 0.5181 → 0.5920 GEN; pool ends empty, shares 0.
TX: https://explorer-studio-dev.genlayer.com/tx/0x1d63615cb6cb14bbee112cbae5888be286647cd5736026faf3cb34bb42be5236

## Final state

`get_pool()`: balance 0, total_shares 0, active coverage 0,
policy_count 2. Both policies readable via `get_policy` with full
settlement records (extracted value, evidence, verdict, payout).
