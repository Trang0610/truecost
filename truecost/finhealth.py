"""Điểm sức khoẻ tài chính theo FinHealth Score® của Financial Health Network (Toolkit 2021).

- 8 câu hỏi, mỗi đáp án có điểm cố định do Financial Health Network công bố.
- FinHealth Score = trung bình điểm 8 câu (trọng số bằng nhau).
- Phân nhóm: 0–39 Dễ tổn thương · 40–79 Tạm xoay xở · 80–100 Khoẻ mạnh.

TrueCost không tự đặt trọng số. Nó chỉ tính lại 3 câu bị khoản trả góp tác động trực tiếp:
- Q3 (tiết kiệm dự phòng): từ số tháng trang trải được, theo đúng các mức tháng/tuần của FinHealth.
- Q5 (mức nợ): từ tỷ lệ trả nợ/thu nhập, ranh giới 25% (nợ tín chấp) và 50% (mọi khoản nợ) theo
  bộ chỉ báo quá tải nợ trong "Over-indebtedness in Great Britain" (ISER, University of Essex, 2010).
- Q1 (chi so với thu): nếu sau khi trả góp số dư hằng tháng âm thì chỉ còn các mức "chi nhiều hơn thu".
Năm câu còn lại (Q2, Q4, Q6, Q7, Q8) và Q1 ban đầu do người dùng tự trả lời.
"""
from __future__ import annotations

# (mã câu, trụ cột, câu hỏi tiếng Việt, [(đáp án, điểm), ...]) — điểm theo FinHealth Score Toolkit 2021
QUESTIONS = {
    "Q1": ("Chi tiêu", "Trong 12 tháng qua, tổng chi tiêu của bạn so với tổng thu nhập thế nào?",
           [("Chi ít hơn thu nhập nhiều", 100), ("Chi ít hơn thu nhập một chút", 75),
            ("Chi xấp xỉ bằng thu nhập", 50), ("Chi nhiều hơn thu nhập một chút", 25),
            ("Chi nhiều hơn thu nhập nhiều", 0)]),
    "Q2": ("Chi tiêu", "Trong 12 tháng qua, bạn thanh toán các hoá đơn thế nào?",
           [("Trả đúng hạn tất cả", 100), ("Trả đúng hạn gần như tất cả", 60),
            ("Trả đúng hạn phần lớn", 40), ("Trả đúng hạn một số", 20), ("Trả đúng hạn rất ít", 0)]),
    "Q3": ("Tiết kiệm", "Chỉ dùng tiền sẵn có (không vay, không rút tiết kiệm dài hạn), bạn trang trải "
                        "chi tiêu được bao lâu?",
           [("6 tháng trở lên", 100), ("3–5 tháng", 75), ("1–2 tháng", 50), ("1–3 tuần", 25),
            ("Dưới 1 tuần", 0)]),
    "Q4": ("Tiết kiệm", "Bạn tự tin đến đâu rằng mình đang làm đủ để đạt các mục tiêu tài chính dài hạn?",
           [("Rất tự tin", 100), ("Khá tự tin", 75), ("Tương đối tự tin", 50), ("Hơi tự tin", 25),
            ("Không tự tin", 0)]),
    "Q5": ("Vay nợ", "Khoản nợ hiện tại của bạn có trong tầm kiểm soát không?",
           [("Không có nợ", 100), ("Nợ trong tầm kiểm soát", 85), ("Nợ hơi quá sức", 40),
            ("Nợ quá sức nhiều", 0)]),
    "Q6": ("Vay nợ", "Bạn tự đánh giá điểm tín dụng (CIC) của mình thế nào?",
           [("Xuất sắc", 100), ("Rất tốt", 80), ("Tốt", 60), ("Trung bình", 40), ("Kém", 0),
            ("Không biết", 0)]),
    "Q7": ("Kế hoạch", "Bạn tự tin đến đâu rằng bảo hiểm của mình đủ hỗ trợ khi có biến cố?",
           [("Rất tự tin", 100), ("Khá tự tin", 75), ("Tương đối tự tin", 50), ("Hơi tự tin", 25),
            ("Không tự tin", 10), ("Không có bảo hiểm nào", 0)]),
    "Q8": ("Kế hoạch", "Bạn đồng ý đến đâu với câu: “Tôi lên kế hoạch tài chính trước”?",
           [("Rất đồng ý", 100), ("Hơi đồng ý", 65), ("Trung lập", 35), ("Hơi không đồng ý", 15),
            ("Rất không đồng ý", 0)]),
}
SELF_REPORTED = ["Q1", "Q2", "Q4", "Q6", "Q7", "Q8"]
COMPUTED = ["Q3", "Q5"]

WEEK = 7 / 30.4375                     # 1 tuần tính theo tháng
UNSECURED_LIMIT = 0.25                 # ISER/BIS 2010: trả nợ tín chấp > 25% thu nhập = quá tải
ALL_DEBT_LIMIT = 0.50                  # ISER/BIS 2010: trả mọi khoản nợ > 50% thu nhập = quá tải

TIERS = [(80, "Khoẻ mạnh tài chính"), (40, "Tạm xoay xở"), (0, "Dễ tổn thương tài chính")]


def label(q: str, points: int) -> str:
    return next(l for l, p in QUESTIONS[q][2] if p == points)


def q3_points(months: float) -> int:
    """Số tháng trang trải được → điểm Q3 (mỗi giá trị rơi vào mức có cận dưới nó đạt tới)."""
    if months >= 6:
        return 100
    if months >= 3:
        return 75
    if months >= 1:
        return 50
    if months >= WEEK:
        return 25
    return 0


def q5_points(debt_payment: float, income: float) -> int:
    """Tổng trả nợ hằng tháng / thu nhập → điểm Q5."""
    if debt_payment <= 0:
        return 100
    ratio = debt_payment / income if income > 0 else float("inf")
    if ratio <= UNSECURED_LIMIT:
        return 85
    if ratio <= ALL_DEBT_LIMIT:
        return 40
    return 0


def q1_after(q1_before: int, surplus_after: float) -> int:
    """Sau khi trả góp, nếu thu không đủ chi thì không thể còn ở mức 'chi ≤ thu'."""
    return min(q1_before, 25) if surplus_after < 0 else q1_before


def tier(score: float) -> str:
    return next(name for cut, name in TIERS if score >= cut)


def finhealth(points: dict[str, int]) -> dict:
    """Điểm FinHealth = trung bình 8 câu; kèm 4 điểm thành phần và phân nhóm."""
    assert set(points) == set(QUESTIONS), "Cần đủ 8 câu Q1–Q8"
    score = sum(points.values()) / 8
    pillars = {}
    for q, (pillar, _, _) in QUESTIONS.items():
        pillars.setdefault(pillar, []).append(points[q])
    return {"score": score, "tier": tier(score),
            "pillars": {k: sum(v) / len(v) for k, v in pillars.items()}, "points": dict(points)}


def assess(answers: dict[str, int], income: float, expenses: float, existing_debt: float,
           fund: float, new_payment: float, upfront_from_fund: float) -> dict:
    """FinHealth trước và sau khi nhận khoản trả góp.

    answers: điểm 6 câu tự trả lời (Q1, Q2, Q4, Q6, Q7, Q8) — trạng thái hiện tại.
    """
    months_before = fund / (expenses + existing_debt) if expenses + existing_debt > 0 else float("inf")
    fund_after = max(fund - upfront_from_fund, 0.0)
    months_after = fund_after / (expenses + existing_debt + new_payment)
    surplus_after = income - expenses - existing_debt - new_payment

    before = {**answers, "Q3": q3_points(months_before), "Q5": q5_points(existing_debt, income)}
    after = {**answers, "Q1": q1_after(answers["Q1"], surplus_after), "Q3": q3_points(months_after),
             "Q5": q5_points(existing_debt + new_payment, income)}
    fb, fa = finhealth(before), finhealth(after)
    return {"before": fb, "after": fa, "delta": fa["score"] - fb["score"],
            "months_before": months_before, "months_after": months_after,
            "dsti_after": (existing_debt + new_payment) / income if income > 0 else float("inf"),
            "surplus_after": surplus_after,
            "changed": [q for q in QUESTIONS if before[q] != after[q]]}
