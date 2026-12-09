"""Tests for the Parametric Cover Pool.

Run: python3 -m unittest tests.test_cover_pool -v
(stdlib only; the genlayer stub replaces the SDK, web and LLM.)

Time is controlled by monkeypatching cover_pool_contract._now;
senders and attached GEN by genlayer_stub.set_sender / set_value;
source fetches and LLM extractions are scripted queues consumed in
leader-then-validator order. GEN payouts are recorded in
genlayer_stub.TRANSFERS as (address, wei) pairs.

All amounts are wei integers. GEN = 10**18 wei.
"""
import json
import unittest

from tests import genlayer_stub

genlayer_stub.install()

from contracts import cover_pool_contract as cp  # noqa: E402

GEN = 10 ** 18
CREATOR = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
UNDERWRITER = "0x1111111111111111111111111111111111111111"
UNDERWRITER2 = "0x2222222222222222222222222222222222222222"
HOLDER = "0x3333333333333333333333333333333333333333"
HOLDER2 = "0x4444444444444444444444444444444444444444"

T0 = 1_800_000_000
NOW = [T0]

SOURCE = "https://api.example.com/btc-price"
SOURCE_TEXT = '{"data":{"amount":"47488.685","currency":"USD"}}'


class CoverPoolTestBase(unittest.TestCase):
    def setUp(self):
        genlayer_stub.reset()
        NOW[0] = T0
        cp._now = lambda: NOW[0]
        self.contract = cp.ParametricCoverPool()
        genlayer_stub.set_sender(CREATOR)

    # -- helpers ---------------------------------------------------------
    def deposit_as(self, sender, wei):
        genlayer_stub.set_sender(sender)
        genlayer_stub.set_value(wei)
        return self.contract.deposit()

    def fund_pool(self, wei=10 * GEN, sender=UNDERWRITER):
        return self.deposit_as(sender, wei)

    def make_policy(self, policy_id="P1", comparator="below",
                    threshold="50000", scale=0, coverage=2 * GEN,
                    premium=GEN // 10, expiry_in=3600,
                    title="BTC below 50000"):
        genlayer_stub.set_sender(CREATOR)
        return self.contract.create_policy(
            policy_id, title, SOURCE, "the BTC/USD spot price amount",
            comparator, threshold, scale, str(coverage), str(premium),
            T0 + expiry_in,
        )

    def buy_as(self, sender, policy_id="P1", premium=GEN // 10):
        genlayer_stub.set_sender(sender)
        genlayer_stub.set_value(premium)
        return self.contract.buy_cover(policy_id)

    def script_extraction(self, value, validator_value=None,
                          evidence="47488.685"):
        """Queue leader+validator fetch/extract for one resolve."""
        if validator_value is None:
            validator_value = value
        genlayer_stub.queue_render([SOURCE_TEXT, SOURCE_TEXT])
        genlayer_stub.queue_responses([
            {"value": value, "evidence": evidence},
            {"value": validator_value, "evidence": evidence},
        ])

    def resolve_at(self, when=T0 + 3600, policy_id="P1"):
        NOW[0] = when
        genlayer_stub.set_sender(CREATOR)
        return self.contract.resolve(policy_id)

    def pool(self):
        return self.contract.get_pool()


class TestPoolSetup(CoverPoolTestBase):
    def test_default_pool_state(self):
        pool = self.pool()
        self.assertEqual(pool["leverage_cap_bp"], 10000)
        self.assertEqual(pool["pool_balance_wei"], 0)
        self.assertEqual(pool["total_shares"], 0)
        self.assertEqual(pool["total_active_coverage_wei"], 0)
        self.assertFalse(pool["configured"])

    def test_configure_pool_sets_cap(self):
        result = self.contract.configure_pool(8000)
        self.assertEqual(result["leverage_cap_bp"], 8000)
        self.assertTrue(result["configured"])

    def test_configure_twice_rejected(self):
        self.contract.configure_pool(8000)
        with self.assertRaises(cp.gl.vm.UserError):
            self.contract.configure_pool(9000)

    def test_configure_after_deposit_rejected(self):
        self.fund_pool()
        with self.assertRaises(cp.gl.vm.UserError):
            self.contract.configure_pool(8000)

    def test_configure_out_of_range_rejected(self):
        for bad in (0, 10001, -5):
            with self.assertRaises(cp.gl.vm.UserError):
                self.contract.configure_pool(bad)

    def test_first_deposit_mints_one_to_one(self):
        result = self.deposit_as(UNDERWRITER, 3 * GEN)
        self.assertEqual(result["shares_minted"], 3 * GEN)
        self.assertEqual(result["pool_balance_wei"], 3 * GEN)
        self.assertEqual(result["total_shares"], 3 * GEN)

    def test_deposit_zero_rejected(self):
        with self.assertRaises(cp.gl.vm.UserError):
            self.deposit_as(UNDERWRITER, 0)

    def test_second_deposit_priced_by_share_value(self):
        # Pool 10 GEN, 10 shares. Premium income lifts balance to
        # 11 GEN without minting shares, so 1 GEN then buys
        # 1 * 10 / 11 shares (floored).
        self.fund_pool(10 * GEN)
        self.make_policy(coverage=2 * GEN, premium=GEN)
        self.buy_as(HOLDER, premium=GEN)
        self.assertEqual(self.pool()["pool_balance_wei"], 11 * GEN)
        result = self.deposit_as(UNDERWRITER2, GEN)
        self.assertEqual(result["shares_minted"], 10 * GEN // 11)
        self.assertEqual(result["total_shares"], 10 * GEN + 10 * GEN // 11)

    def test_deposit_dust_minting_zero_shares_rejected(self):
        # Inflate share price: 1 wei deposit (1 share), then premium
        # income of 1000 wei makes 1 share worth 1001 wei, so a
        # further 1 wei deposit would mint 0 shares.
        self.deposit_as(UNDERWRITER, 1)
        self.make_policy(coverage=1001, premium=1000)
        self.buy_as(HOLDER, premium=1000)
        with self.assertRaises(cp.gl.vm.UserError):
            self.deposit_as(UNDERWRITER2, 1)


class TestWithdraw(CoverPoolTestBase):
    def test_withdraw_full_round_trip(self):
        self.fund_pool(4 * GEN)
        genlayer_stub.set_sender(UNDERWRITER)
        result = self.contract.withdraw(str(4 * GEN))
        self.assertEqual(result["paid_wei"], 4 * GEN)
        self.assertEqual(result["pool_balance_wei"], 0)
        self.assertEqual(genlayer_stub.TRANSFERS,
                         [(UNDERWRITER, 4 * GEN)])

    def test_withdraw_partial_keeps_remainder(self):
        self.fund_pool(4 * GEN)
        genlayer_stub.set_sender(UNDERWRITER)
        result = self.contract.withdraw(str(GEN))
        self.assertEqual(result["paid_wei"], GEN)
        self.assertEqual(self.pool()["total_shares"], 3 * GEN)
        record = self.contract.get_underwriter(UNDERWRITER)
        self.assertEqual(record["shares"], 3 * GEN)
        self.assertEqual(record["redeemable_wei"], 3 * GEN)

    def test_withdraw_more_than_held_rejected(self):
        self.fund_pool(GEN)
        genlayer_stub.set_sender(UNDERWRITER)
        with self.assertRaises(cp.gl.vm.UserError):
            self.contract.withdraw(str(2 * GEN))

    def test_withdraw_zero_rejected(self):
        self.fund_pool(GEN)
        genlayer_stub.set_sender(UNDERWRITER)
        with self.assertRaises(cp.gl.vm.UserError):
            self.contract.withdraw("0")

    def test_withdraw_breaching_solvency_rejected(self):
        # Pool 10 GEN fully backing 10 GEN of coverage (cap 1.0):
        # any withdrawal would leave coverage > balance.
        self.fund_pool(10 * GEN)
        self.make_policy(coverage=10 * GEN, premium=GEN // 10)
        # premium lifts balance to 10.1, coverage 10 -> headroom 0.1
        self.buy_as(HOLDER)
        genlayer_stub.set_sender(UNDERWRITER)
        with self.assertRaises(cp.gl.vm.UserError):
            self.contract.withdraw(str(GEN))
        # Withdrawing exactly the headroom is allowed: share price is
        # 10.1 GEN / 10 shares, so burning shares worth 0.1 GEN works.
        shares_for_headroom = (GEN // 10) * (10 * GEN) // (101 * GEN // 10)
        result = self.contract.withdraw(str(shares_for_headroom))
        self.assertLessEqual(result["paid_wei"], GEN // 10)
        pool = self.pool()
        self.assertGreaterEqual(pool["solvency_headroom_wei"], 0)

    def test_shares_appreciate_with_retained_premium(self):
        self.fund_pool(10 * GEN)
        self.make_policy(comparator="above", threshold="50000",
                         coverage=2 * GEN, premium=GEN)
        self.buy_as(HOLDER, premium=GEN)
        self.script_extraction("47488.685")
        self.resolve_at()
        record = self.contract.get_underwriter(UNDERWRITER)
        # Premium retained: 10 shares now redeem 11 GEN.
        self.assertEqual(record["redeemable_wei"], 11 * GEN)


class TestCreatePolicy(CoverPoolTestBase):
    def test_create_policy_stores_fields(self):
        policy = self.make_policy()
        self.assertEqual(policy["status"], "open")
        self.assertEqual(policy["comparator"], "below")
        self.assertEqual(policy["threshold"], 50000)
        self.assertEqual(policy["coverage_wei"], 2 * GEN)
        self.assertEqual(policy["premium_wei"], GEN // 10)
        self.assertEqual(policy["expiry"], T0 + 3600)
        self.assertEqual(self.pool()["policy_count"], 1)

    def test_duplicate_policy_id_rejected(self):
        self.make_policy()
        with self.assertRaises(cp.gl.vm.UserError):
            self.make_policy()

    def test_bad_comparator_rejected(self):
        with self.assertRaises(cp.gl.vm.UserError):
            self.make_policy(comparator="equals")

    def test_scale_out_of_range_rejected(self):
        with self.assertRaises(cp.gl.vm.UserError):
            self.make_policy(scale=7)
        with self.assertRaises(cp.gl.vm.UserError):
            self.make_policy(scale=-1)

    def test_premium_must_be_below_coverage(self):
        with self.assertRaises(cp.gl.vm.UserError):
            self.make_policy(coverage=GEN, premium=GEN)
        with self.assertRaises(cp.gl.vm.UserError):
            self.make_policy(coverage=GEN, premium=2 * GEN)

    def test_zero_amounts_rejected(self):
        with self.assertRaises(cp.gl.vm.UserError):
            self.make_policy(coverage=0)
        with self.assertRaises(cp.gl.vm.UserError):
            self.make_policy(premium=0)

    def test_expiry_too_soon_rejected(self):
        with self.assertRaises(cp.gl.vm.UserError):
            self.make_policy(expiry_in=60)

    def test_expiry_too_far_rejected(self):
        with self.assertRaises(cp.gl.vm.UserError):
            self.make_policy(expiry_in=31 * 24 * 3600)

    def test_bad_source_url_rejected(self):
        genlayer_stub.set_sender(CREATOR)
        with self.assertRaises(cp.gl.vm.UserError):
            self.contract.create_policy(
                "PX", "t", "ftp://example.com", "the value", "below",
                "1", 0, str(GEN), str(GEN // 10), T0 + 3600)

    def test_threshold_parsing(self):
        policy = self.make_policy(threshold="-250", scale=2)
        self.assertEqual(policy["threshold"], -250)
        with self.assertRaises(cp.gl.vm.UserError):
            self.make_policy(policy_id="P2", threshold="12.5")
        with self.assertRaises(cp.gl.vm.UserError):
            self.make_policy(policy_id="P3", threshold="abc")

    def test_amount_string_validation(self):
        with self.assertRaises(cp.gl.vm.UserError):
            self.contract.create_policy(
                "PX", "t", SOURCE, "the value", "below", "1", 0,
                "1.5", str(GEN // 10), T0 + 3600)
        with self.assertRaises(cp.gl.vm.UserError):
            self.contract.create_policy(
                "PY", "t", SOURCE, "the value", "below", "1", 0,
                str(GEN), "-5", T0 + 3600)


class TestBuyCover(CoverPoolTestBase):
    def test_buy_cover_activates_and_funds_pool(self):
        self.fund_pool(10 * GEN)
        self.make_policy()
        result = self.buy_as(HOLDER)
        self.assertEqual(result["policyholder"], HOLDER)
        self.assertEqual(result["pool_balance_wei"], 10 * GEN + GEN // 10)
        self.assertEqual(result["total_active_coverage_wei"], 2 * GEN)
        policy = self.contract.get_policy("P1")
        self.assertEqual(policy["status"], "active")
        self.assertEqual(policy["policyholder"], HOLDER)

    def test_buy_requires_exact_premium(self):
        self.fund_pool(10 * GEN)
        self.make_policy()
        with self.assertRaises(cp.gl.vm.UserError):
            self.buy_as(HOLDER, premium=GEN // 10 - 1)
        with self.assertRaises(cp.gl.vm.UserError):
            self.buy_as(HOLDER, premium=GEN // 10 + 1)
        self.assertEqual(self.contract.get_policy("P1")["status"], "open")

    def test_buy_after_expiry_rejected(self):
        self.fund_pool(10 * GEN)
        self.make_policy()
        NOW[0] = T0 + 3600
        with self.assertRaises(cp.gl.vm.UserError):
            self.buy_as(HOLDER)

    def test_buy_twice_rejected(self):
        self.fund_pool(10 * GEN)
        self.make_policy()
        self.buy_as(HOLDER)
        with self.assertRaises(cp.gl.vm.UserError):
            self.buy_as(HOLDER2)

    def test_buy_unknown_policy_rejected(self):
        self.fund_pool(10 * GEN)
        with self.assertRaises(cp.gl.vm.UserError):
            self.buy_as(HOLDER, policy_id="NOPE")

    def test_solvency_cap_rejects_oversized_cover(self):
        # Pool 1 GEN, cap 1.0: coverage 2 GEN can never be sold,
        # even after the premium joins the pool.
        self.fund_pool(GEN)
        self.make_policy(coverage=2 * GEN, premium=GEN // 10)
        with self.assertRaises(cp.gl.vm.UserError):
            self.buy_as(HOLDER)
        self.assertEqual(self.contract.get_policy("P1")["status"], "open")
        self.assertEqual(self.pool()["pool_balance_wei"], GEN)

    def test_solvency_cap_boundary_exactly_at_cap_allowed(self):
        # Pool 10 GEN; coverage 10.1 GEN with premium 0.1 GEN:
        # after buy balance 10.1, coverage 10.1 -> exactly at cap.
        self.fund_pool(10 * GEN)
        self.make_policy(coverage=101 * GEN // 10, premium=GEN // 10)
        result = self.buy_as(HOLDER)
        self.assertEqual(result["total_active_coverage_wei"],
                         101 * GEN // 10)
        self.assertEqual(self.pool()["solvency_headroom_wei"], 0)

    def test_solvency_cap_below_one(self):
        # Cap 0.5: pool 10 GEN backs at most 5 GEN of coverage.
        self.contract.configure_pool(5000)
        self.fund_pool(10 * GEN)
        self.make_policy(coverage=6 * GEN, premium=GEN // 10)
        with self.assertRaises(cp.gl.vm.UserError):
            self.buy_as(HOLDER)
        self.make_policy(policy_id="P2", coverage=5 * GEN,
                         premium=GEN // 10)
        result = self.buy_as(HOLDER, policy_id="P2")
        self.assertEqual(result["total_active_coverage_wei"], 5 * GEN)

    def test_second_cover_rejected_when_cap_reached(self):
        self.fund_pool(10 * GEN)
        self.make_policy(coverage=10 * GEN, premium=GEN // 10)
        self.buy_as(HOLDER)
        self.make_policy(policy_id="P2", coverage=GEN, premium=GEN // 10)
        with self.assertRaises(cp.gl.vm.UserError):
            self.buy_as(HOLDER2, policy_id="P2")


class TestResolve(CoverPoolTestBase):
    def setUp(self):
        super().setUp()
        self.fund_pool(10 * GEN)
        self.make_policy()
        self.buy_as(HOLDER)

    def test_resolve_before_expiry_rejected(self):
        NOW[0] = T0 + 3599
        with self.assertRaises(cp.gl.vm.UserError):
            self.contract.resolve("P1")

    def test_triggered_pays_full_coverage(self):
        self.script_extraction("47488.685")
        policy = self.resolve_at()
        self.assertEqual(policy["status"], "resolved_triggered")
        self.assertTrue(policy["triggered"])
        self.assertEqual(policy["value_scaled"], 47488)
        self.assertEqual(policy["payout_wei"], 2 * GEN)
        self.assertEqual(genlayer_stub.TRANSFERS, [(HOLDER, 2 * GEN)])
        pool = self.pool()
        self.assertEqual(pool["pool_balance_wei"], 10 * GEN + GEN // 10 - 2 * GEN)
        self.assertEqual(pool["total_active_coverage_wei"], 0)

    def test_not_triggered_retains_premium(self):
        self.script_extraction("51234.50")
        policy = self.resolve_at()
        self.assertEqual(policy["status"], "resolved_not_triggered")
        self.assertFalse(policy["triggered"])
        self.assertEqual(policy["payout_wei"], 0)
        self.assertEqual(genlayer_stub.TRANSFERS, [])
        pool = self.pool()
        self.assertEqual(pool["pool_balance_wei"], 10 * GEN + GEN // 10)
        self.assertEqual(pool["total_active_coverage_wei"], 0)

    def test_threshold_equality_never_triggers_below(self):
        self.script_extraction("50000")
        policy = self.resolve_at()
        self.assertEqual(policy["status"], "resolved_not_triggered")

    def test_threshold_equality_never_triggers_above(self):
        self.make_policy(policy_id="P2", comparator="above",
                         threshold="50000", title="BTC above 50000")
        self.buy_as(HOLDER2, policy_id="P2")
        self.script_extraction("50000")
        policy = self.resolve_at(policy_id="P2")
        self.assertEqual(policy["status"], "resolved_not_triggered")
        self.assertEqual(genlayer_stub.TRANSFERS, [])

    def test_above_comparator_triggers(self):
        self.make_policy(policy_id="P2", comparator="above",
                         threshold="40000", title="BTC above 40000")
        self.buy_as(HOLDER2, policy_id="P2")
        self.script_extraction("47488.685")
        policy = self.resolve_at(policy_id="P2")
        self.assertEqual(policy["status"], "resolved_triggered")
        self.assertEqual(genlayer_stub.TRANSFERS, [(HOLDER2, 2 * GEN)])

    def test_undetermined_voids_and_refunds_premium(self):
        self.script_extraction(None)
        policy = self.resolve_at()
        self.assertEqual(policy["status"], "voided")
        self.assertEqual(policy["refund_wei"], GEN // 10)
        self.assertEqual(policy["payout_wei"], 0)
        self.assertEqual(genlayer_stub.TRANSFERS,
                         [(HOLDER, GEN // 10)])
        pool = self.pool()
        self.assertEqual(pool["pool_balance_wei"], 10 * GEN)
        self.assertEqual(pool["total_active_coverage_wei"], 0)

    def test_unparseable_extraction_voids(self):
        self.script_extraction("about fifty thousand")
        policy = self.resolve_at()
        self.assertEqual(policy["status"], "voided")
        self.assertEqual(genlayer_stub.TRANSFERS,
                         [(HOLDER, GEN // 10)])

    def test_validator_disagreement_blocks_settlement(self):
        self.script_extraction("47488.685", validator_value="51234.50")
        with self.assertRaises(cp.gl.vm.UserError):
            self.resolve_at()
        policy = self.contract.get_policy("P1")
        self.assertEqual(policy["status"], "active")
        self.assertEqual(genlayer_stub.TRANSFERS, [])
        self.assertEqual(self.pool()["total_active_coverage_wei"], 2 * GEN)

    def test_double_resolve_rejected(self):
        self.script_extraction("47488.685")
        self.resolve_at()
        with self.assertRaises(cp.gl.vm.UserError):
            self.contract.resolve("P1")

    def test_resolve_unbought_policy_expires_it(self):
        self.make_policy(policy_id="P2")
        NOW[0] = T0 + 3600
        policy = self.contract.resolve("P2")
        self.assertEqual(policy["status"], "expired")
        self.assertEqual(genlayer_stub.TRANSFERS, [])

    def test_scaled_value_comparison(self):
        # Scale 2: threshold 4748868 means 47488.68; extracted
        # 47488.685 truncates to 4748868 -> equality -> no trigger
        # for "below"; 47488.68 exactly also equal; 47488.67 triggers.
        self.make_policy(policy_id="P2", threshold="4748868", scale=2,
                         title="BTC below 47488.68")
        self.buy_as(HOLDER2, policy_id="P2")
        self.script_extraction("47488.685")
        policy = self.resolve_at(policy_id="P2")
        self.assertEqual(policy["value_scaled"], 4748868)
        self.assertEqual(policy["status"], "resolved_not_triggered")

    def test_pro_rata_payout_when_pool_short(self):
        # Craft the shortfall state the pro-rata rule guards against:
        # pool balance below total active coverage (as after a lost
        # external-message transfer). Coverage 2 GEN, active total
        # 4 GEN, balance 3 GEN -> payout = 2 * 3 / 4 = 1.5 GEN.
        self.make_policy(policy_id="P2", coverage=2 * GEN,
                         premium=GEN // 10)
        self.buy_as(HOLDER2, policy_id="P2")
        pool = json.loads(self.contract.pool["pool"])
        pool["pool_balance_wei"] = 3 * GEN
        self.contract.pool["pool"] = json.dumps(pool)
        self.script_extraction("47488.685")
        policy = self.resolve_at()
        self.assertEqual(policy["status"], "resolved_triggered")
        self.assertEqual(policy["payout_wei"], 3 * GEN // 2)
        self.assertEqual(genlayer_stub.TRANSFERS,
                         [(HOLDER, 3 * GEN // 2)])
        pool_after = self.pool()
        self.assertEqual(pool_after["pool_balance_wei"], 3 * GEN // 2)
        self.assertEqual(pool_after["total_active_coverage_wei"], 2 * GEN)


class TestPureMath(unittest.TestCase):
    def test_parse_decimal_scaled(self):
        cases = [
            ("47488.685", 0, 47488),
            ("47488.685", 2, 4748868),
            ("47488.685", 3, 47488685),
            ("47488.685", 6, 47488685000),
            ("0.5", 2, 50),
            (".5", 2, 50),
            ("-12.25", 2, -1225),
            ("100", 0, 100),
            ("+7", 0, 7),
            (" 42 ", 0, 42),
            ("1.999", 2, 199),  # truncation toward zero
            ("-1.999", 2, -199),
        ]
        for raw, scale, expected in cases:
            self.assertEqual(cp._parse_decimal_scaled(raw, scale), expected,
                             raw)

    def test_parse_decimal_scaled_rejects_garbage(self):
        for raw in ("", "abc", "47,488.68", "1e5", "1.2.3", "$50",
                    "50 USD", "-", ".", "12a", "1 2"):
            self.assertIsNone(cp._parse_decimal_scaled(raw, 2), raw)
        self.assertIsNone(cp._parse_decimal_scaled(None, 2))
        self.assertIsNone(cp._parse_decimal_scaled(12.5, 2))

    def test_compute_payout(self):
        self.assertEqual(cp._compute_payout(100, 1000, 400), 100)
        self.assertEqual(cp._compute_payout(100, 400, 400), 100)
        self.assertEqual(cp._compute_payout(100, 200, 400), 50)
        self.assertEqual(cp._compute_payout(100, 0, 400), 0)
        self.assertEqual(cp._compute_payout(100, 300, 0), 0)
        self.assertEqual(cp._compute_payout(0, 300, 400), 0)
        # Floor: 100 * 333 / 400 = 83.25 -> 83
        self.assertEqual(cp._compute_payout(100, 333, 400), 83)

    def test_solvency_holds(self):
        self.assertTrue(cp._solvency_holds(100, 100, 10000))
        self.assertFalse(cp._solvency_holds(101, 100, 10000))
        self.assertTrue(cp._solvency_holds(50, 100, 5000))
        self.assertFalse(cp._solvency_holds(51, 100, 5000))
        self.assertTrue(cp._solvency_holds(0, 0, 10000))

    def test_share_math(self):
        self.assertEqual(cp._shares_for_deposit(100, 0, 0), 100)
        self.assertEqual(cp._shares_for_deposit(100, 1000, 2000), 50)
        self.assertEqual(cp._redeem_value(50, 1000, 2000), 100)
        self.assertEqual(cp._redeem_value(50, 0, 2000), 0)

    def test_is_triggered_strict(self):
        self.assertTrue(cp._is_triggered("below", 99, 100))
        self.assertFalse(cp._is_triggered("below", 100, 100))
        self.assertTrue(cp._is_triggered("above", 101, 100))
        self.assertFalse(cp._is_triggered("above", 100, 100))


class TestViews(CoverPoolTestBase):
    def test_get_policy_unknown_returns_none(self):
        self.assertIsNone(self.contract.get_policy("NOPE"))

    def test_get_underwriter_unknown(self):
        record = self.contract.get_underwriter(HOLDER)
        self.assertEqual(record["shares"], 0)
        self.assertEqual(record["redeemable_wei"], 0)

    def test_pool_view_reports_headroom(self):
        self.fund_pool(10 * GEN)
        self.make_policy(coverage=4 * GEN, premium=GEN // 10)
        self.buy_as(HOLDER)
        pool = self.pool()
        self.assertEqual(pool["max_coverage_wei"], 10 * GEN + GEN // 10)
        self.assertEqual(pool["solvency_headroom_wei"],
                         10 * GEN + GEN // 10 - 4 * GEN)


if __name__ == "__main__":
    unittest.main()
