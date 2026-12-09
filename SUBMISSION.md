# Portal submission text — Parametric Cover Pool (Intelligent Contract)

Copy the sections below into the GenLayer Builder portal
(Intelligent Contracts contribution). Replace `<REPO-URL>` with the
public GitHub URL of this repo once pushed.

## Title

Parametric Cover Pool — pooled underwriting capital, solvency-capped parametric cover and deterministic pro-rata settlement

## Description

A reusable Intelligent Contract that runs a parametric insurance market with no claims adjuster. Underwriters deposit GEN into a shared cover pool (payable) and receive shares priced against the pool balance, so retained premiums accrue to share value. Anyone creates a policy that freezes, before any cover is sold, one official resolution source, the numeric value to extract from it, a strict below/above threshold as a scaled integer, a coverage amount, a premium and an expiry. A policyholder buys cover by paying the exact premium; the buy is rejected unless the pool stays solvent afterwards (total active coverage × 10000 ≤ pool balance × leverage cap, cap at most fully collateralised). After expiry anyone resolves: validators fetch the fixed source and use an LLM only to extract the numeric value as a decimal string, which the contract parses to a scaled integer with pure integer arithmetic — validators must agree on that integer exactly, unparseable extractions void the policy and refund the premium, and the trigger comparison plus all payout math are deterministic. Triggered policies pay coverage, pro-rata if the pool is ever short; untriggered premiums stay in the pool. Underwriters withdraw by burning shares only while solvency still holds. The mechanism is an insurance market structure — pooled capital, share accounting, a solvency invariant and pro-rata settlement — distinct from evidence-screening, rubric evaluation, pairwise ranking and forecast-scoring contracts; the LLM never judges an outcome. Live on Studio Next with two completed lifecycles (one triggered payout, one retained premium); 57 tests pass.

## What it judges

Whether a pre-registered numeric trigger fired, and what the pool owes: every deposit, share balance, policy term, premium, extracted value, trigger verdict and payout is stored on-chain and readable via `get_pool()`, `get_policy(policy_id)` and `get_underwriter(address)`. The LLM extracts a number; the contract decides and pays.

## Evidence links

- Repository: <REPO-URL>
- Contract source: <REPO-URL>/blob/main/contracts/cover_pool_contract.py
- Live contract (Studio Next, chain 61997): 0x2D88038E141A921776076DFe7d9369350014D539
- Explorer (contract): https://explorer-studio-dev.genlayer.com/address/0x2D88038E141A921776076DFe7d9369350014D539
- Deploy TX: https://explorer-studio-dev.genlayer.com/tx/0xcfbec584b12353034c659c3f62310c584a627ea996d94e2683580866081e7dad
- Lifecycle 1 (triggered payout): deposit https://explorer-studio-dev.genlayer.com/tx/0xd764e235b0450bdf1de699474cbb53a3a1e889a29c8824ead5e58daed15fc2ae · create https://explorer-studio-dev.genlayer.com/tx/0xbc3c604f1f4f80ee6449cce678380a73ea79fca38f3b57fb502c8e68de2ccbb9 · buy https://explorer-studio-dev.genlayer.com/tx/0x5cefda44a8731df0f83a20f2f3072b13cc1f1b574cd442bfa4fe12a23f0e9023 · resolve+payout https://explorer-studio-dev.genlayer.com/tx/0x9b8f71b6dcd490f24f50817fb36b91a7a3e55c3822d29380a88995f049cda5f3
- Lifecycle 2 (premium retained): create https://explorer-studio-dev.genlayer.com/tx/0x8db95d3ba87210935dcdffd7336cc4f4a302c5396f3528be2dd5639161a2055c · buy https://explorer-studio-dev.genlayer.com/tx/0x1b86a7ee77c07fa54ae9e3e057c23d792b0def540d85c645a620e60ced49091f · resolve https://explorer-studio-dev.genlayer.com/tx/0xa9fa09a0adc82a826b7a632920dc6a999bc7fe959e48e5052a9660a5603c4623 · underwriter withdraw https://explorer-studio-dev.genlayer.com/tx/0x1d63615cb6cb14bbee112cbae5888be286647cd5736026faf3cb34bb42be5236
- On-chain proof doc: <REPO-URL>/blob/main/ONCHAIN_PROOF.md
- Tests: 57/57 passing locally (stdlib unittest, stubbed genlayer module) — `python3 -m unittest tests.test_cover_pool`
