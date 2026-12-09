# Parametric Cover Pool — GenLayer Intelligent Contract

A risk-pooling insurance primitive for GenLayer: underwriters fund a
shared cover pool and receive shares; policyholders buy binary
parametric cover against measurable real-world triggers; settlement is
automatic and deterministic — no claims adjuster, no discretionary
payout decision.

## How it works

1. **Underwrite.** `deposit()` (payable) adds GEN to the pool and
   mints shares at the current share price
   (`shares = amount × total_shares / pool_balance`, 1:1 for the
   first deposit). Retained premiums raise the share price.
2. **Create a policy.** `create_policy(...)` freezes on-chain, before
   any cover is sold: a title, ONE official source URL, an extraction
   instruction naming the numeric value to read, a comparator
   (`below`/`above`), a threshold as a scaled integer, a decimal
   scale (0–6), a coverage amount, a premium, and an expiry.
3. **Buy cover.** `buy_cover(policy_id)` (payable) requires the exact
   premium and enforces the solvency invariant afterwards:

   ```
   total_active_coverage × 10000 ≤ pool_balance × leverage_cap_bp
   ```

   The leverage cap is at most 10000 bp (fully collateralised); it
   can be set once before the first deposit via `configure_pool`.
   Oversized cover is rejected, not partially filled.
4. **Resolve.** After expiry anyone calls `resolve(policy_id)`.
   Validators fetch the fixed source and use an LLM **only** to
   extract the numeric value as a decimal string. The contract
   parses it to a scaled integer with pure integer arithmetic
   (truncation toward zero beyond the scale; commas/exponents/garbage
   parse to "undetermined", never guessed), and validators must
   agree on that integer exactly. The trigger comparison is strict
   (equality never triggers) and all payout math is deterministic.
5. **Settle.**
   - Triggered → the policyholder is paid the coverage, pro-rata
     (`coverage × pool_balance / total_active_coverage`, floored) if
     the pool is ever short.
   - Not triggered → the premium stays in the pool for underwriters.
   - Source determines no value → the policy is voided and the
     premium is refunded.
   - Unbought at expiry → the policy simply expires.
6. **Withdraw.** `withdraw(shares)` burns shares at the current
   share price, but only while the solvency invariant still holds
   after the withdrawal.

Payouts are emitted as GEN transfers through a single EVM-interface
emission point (`_send_gen`); accounting is updated before emission,
so a payout can never be double-spent.

## Mechanism novelty

Prior submissions in this series screened evidence (Bug Bounty Report
Verifier — rejected for mechanism repetition), evaluated milestone
deliverables against rubrics (PEV V5, Milestone Freelance Evaluator,
genlayer-freelance-evaluator), ranked candidates pairwise
(Comparative Ranking Oracle), and scored copy-proof forecasts with
sender-bound commitments and Brier scoring (Commit-Reveal Forecast
Resolver). This contract does none of those things. Its mechanism is
an insurance market structure: pooled underwriting capital with
share accounting, a solvency invariant enforced at buy and withdraw
time, source-bound numeric extraction with exact-integer validator
agreement, and deterministic pro-rata settlement. The LLM's role is
narrower than in every prior contract — it extracts a number and
never judges an outcome; the comparison and the money math are
recomputed identically by every validator from stored state.

## Contract

- Source: `contracts/cover_pool_contract.py`
- Studio Next (chain 61997): `0x2D88038E141A921776076DFe7d9369350014D539`
- Explorer: https://explorer-studio-dev.genlayer.com/address/0x2D88038E141A921776076DFe7d9369350014D539
- Deploy TX: https://explorer-studio-dev.genlayer.com/tx/0xcfbec584b12353034c659c3f62310c584a627ea996d94e2683580866081e7dad
- On-chain code verified byte-identical to the local source
  (sha256 `80c6e8f922b07505e8dd3b8d0f47e6ac54eef155bfdf31d8a1d298dc3b370559`).

## On-chain lifecycle proof

See `ONCHAIN_PROOF.md` for the full transaction list: pool funded →
policy created → cover bought → resolved → payout, plus a second
policy whose premium was retained.

## Tests

57 tests, stdlib `unittest` with a stubbed `genlayer` module
(direct-mode, same style as the Commit-Reveal Forecast Resolver):

```
python3 -m unittest tests.test_cover_pool -v
```

Coverage includes: share mint/burn pricing, solvency-cap rejection
at buy and withdraw (including the exact-cap boundary and a
sub-1.0 cap), exact-premium enforcement, strict threshold
comparison at equality, scaled-decimal parsing (truncation,
negatives, garbage rejection), triggered payout, premium retention,
void-and-refund, validator-disagreement blocking settlement, and
the pro-rata shortfall payout.

## Layout

- `contracts/cover_pool_contract.py` — the Intelligent Contract
- `tests/` — stub + test suite
- `scripts/` — deploy/call builders, signer, lifecycle smoke runner
