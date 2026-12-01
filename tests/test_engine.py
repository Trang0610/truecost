import numpy as np
import pytest

from truecost.engine import (Budget, Plan, compare, evaluate, flat_to_reducing, irr, max_late_run,
                             monte_carlo, quick_check, schedule, stress_test)

CASH = 19_000_000


def zero_pct_plan():
    # Ví dụ trong slide: giá trả góp 20tr, trả trước 6tr, 6 tháng 0%, bảo hiểm 4% khoản vay, thu hộ 11k
    return Plan("CTTC 0%", price=20e6, down=6e6, months=6, fee_upfront_pct=0.04, fee_monthly=11_000)


def test_zero_pct_hidden_cost():
    m = evaluate(zero_pct_plan(), CASH)
    assert m["Lãi thực/tháng"] == pytest.approx(0.036269, abs=1e-5)
    assert m["EAR"] == pytest.approx(0.5335, abs=1e-3)
    assert m["Chênh lệch danh nghĩa"] == pytest.approx(1_626_000)


def test_cash_plan_is_zero_cost():
    m = evaluate(Plan("Trả thẳng", price=CASH), CASH)
    assert m["Chênh lệch danh nghĩa"] == 0
    assert m["APR"] is None


def test_true_zero_interest_has_zero_irr():
    p = Plan("0% thật", price=CASH, down=0, months=12)
    assert evaluate(p, CASH)["Lãi thực/tháng"] == pytest.approx(0.0)


def test_reducing_schedule_amortizes_fully():
    p = Plan("x", price=12e6, months=12, rate=0.015, rate_type="reducing")
    s = schedule(p)
    assert s["Gốc"].sum() == pytest.approx(12e6)
    assert s["Dư nợ"].iloc[-1] == pytest.approx(0, abs=1e-3)
    assert evaluate(p, 12e6)["Lãi thực/tháng"] == pytest.approx(0.015, abs=1e-9)


def test_flat_rate_is_more_expensive_than_it_looks():
    r = flat_to_reducing(0.02, 12)
    assert r == pytest.approx(0.03475, abs=1e-4)  # ~1.74x


def test_quick_check_matches_plan():
    q = quick_check(CASH, down=6e6 + 560_000, monthly=14e6 / 6 + 11_000, months=6)
    assert q["Lãi thực/tháng"] == pytest.approx(0.036269, abs=1e-5)


def test_save_then_buy_cheaper_in_npv():
    df = compare([Plan("Chờ", price=CASH, wait_months=3), Plan("Ngay", price=CASH)], CASH, 0.06)
    assert df.iloc[0]["Phương án"] == "Chờ"
    assert df.iloc[0]["Chênh lệch NPV"] < 0


def test_irr_undefined_when_nothing_borrowed():
    assert irr(np.array([-1.0, -1.0])) is None


def test_stress_no_shock_no_late():
    b = Budget(income=10e6, expenses=6e6, emergency_fund=2e6)
    st = stress_test(b, np.full(6, 2.5e6))
    assert not st["Trễ hạn"].any()


def test_stress_shock_causes_late_and_penalty():
    b = Budget(income=10e6, expenses=6e6, emergency_fund=0)
    st = stress_test(b, np.full(6, 3e6), shock_pct=1.0, shock_start=2, shock_len=2,
                     late_fee=150_000, late_rate=0.03)
    assert st["Trễ hạn"].any() and st["Phạt"].sum() > 0


def test_monte_carlo_bounds_and_monotonic():
    b = Budget(income=10e6, expenses=6e6, emergency_fund=1e6)
    low = monte_carlo(b, np.full(12, 2e6), n_sims=2000, p_loss=0.0, income_vol=0.05)
    high = monte_carlo(b, np.full(12, 2e6), n_sims=2000, p_loss=0.10, income_vol=0.30)
    assert 0 <= low["P(trễ hạn ≥1 kỳ)"] <= high["P(trễ hạn ≥1 kỳ)"] <= 1


def test_arrears_is_two_consecutive_late():
    assert max_late_run([False, True, False, True]) == 1
    assert max_late_run([False, True, True, False]) == 2
    b = Budget(income=10e6, expenses=6e6, emergency_fund=1e6)
    mc = monte_carlo(b, np.full(12, 2e6), n_sims=2000, p_loss=0.05, income_vol=0.2)
    assert 0 <= mc["P(nợ quá hạn)"] <= mc["P(trễ hạn ≥1 kỳ)"] <= 1
