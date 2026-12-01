import pytest

from truecost.finhealth import (QUESTIONS, WEEK, assess, finhealth, q1_after, q3_points, q5_points,
                                tier)

ANS = {"Q1": 75, "Q2": 100, "Q4": 50, "Q6": 60, "Q7": 25, "Q8": 65}


def test_point_tables_match_toolkit():
    pts = {q: [p for _, p in opts] for q, (_, _, opts) in QUESTIONS.items()}
    assert pts["Q2"] == [100, 60, 40, 20, 0]
    assert pts["Q5"] == [100, 85, 40, 0]
    assert pts["Q7"] == [100, 75, 50, 25, 10, 0]
    assert pts["Q8"] == [100, 65, 35, 15, 0]


@pytest.mark.parametrize("m,p", [(6, 100), (5.9, 75), (3, 75), (1, 50), (0.99, 25), (WEEK, 25),
                                 (0.2, 0)])
def test_q3_bins(m, p):
    assert q3_points(m) == p


@pytest.mark.parametrize("pay,p", [(0, 100), (2.5e6, 85), (2.51e6, 40), (5e6, 40), (5.01e6, 0)])
def test_q5_bins(pay, p):
    assert q5_points(pay, 10e6) == p


def test_q1_capped_when_deficit():
    assert q1_after(100, -1) == 25 and q1_after(0, -1) == 0 and q1_after(75, 0) == 75


def test_tiers():
    assert tier(80) == "Khoẻ mạnh tài chính" and tier(79.9) == "Tạm xoay xở" and tier(39.9).startswith("Dễ")


def test_scenario3():
    r = assess(ANS, income=10e6, expenses=6.5e6, existing_debt=0, fund=10e6,
               new_payment=2_344_333, upfront_from_fund=6_560_000)
    assert r["before"]["score"] == pytest.approx(65.625)
    assert r["after"]["score"] == pytest.approx(60.625)
    assert r["changed"] == ["Q3", "Q5"]
    assert r["after"]["tier"] == "Tạm xoay xở"


def test_equal_weights():
    assert finhealth({q: 100 for q in QUESTIONS})["score"] == 100
    assert finhealth({**{q: 0 for q in QUESTIONS}, "Q1": 80})["score"] == 10
