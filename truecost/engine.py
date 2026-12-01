"""TrueCost engine — tính chi phí thực của mua trả góp.

Quy ước:
- Tiền tính bằng VND, kỳ = tháng.
- Lãi suất trong code là số thập phân theo THÁNG (0.02 = 2%/tháng).
- "Giá trả thẳng" (cash_price) = số tiền thấp nhất để sở hữu sản phẩm ngay hôm nay
  (đã trừ mọi ưu đãi tiền mặt). Mọi phương án được so với mốc này.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import brentq


# --------------------------------------------------------------------------- #
# 1. Mô hình phương án
# --------------------------------------------------------------------------- #
@dataclass
class Plan:
    name: str
    price: float                  # giá áp dụng cho phương án này (trả góp thường mất ưu đãi)
    down: float = 0.0             # trả trước
    months: int = 0               # 0 = trả thẳng
    rate: float = 0.0             # lãi/tháng (thập phân)
    rate_type: str = "flat"       # "flat" (lãi phẳng trên gốc ban đầu) | "reducing" (dư nợ giảm dần)
    fee_upfront: float = 0.0      # phí một lần trả ngay (hồ sơ...), VND
    fee_upfront_pct: float = 0.0  # phí một lần theo % khoản vay (bảo hiểm, phí chuyển đổi thẻ)
    fee_monthly: float = 0.0      # phí cố định mỗi kỳ (thu hộ...), VND
    wait_months: int = 0          # >0: tiết kiệm rồi mua sau N tháng (trả thẳng tại tháng N)

    @property
    def is_installment(self) -> bool:
        return self.months > 0

    @property
    def loan(self) -> float:
        return max(self.price - self.down, 0.0) if self.is_installment else 0.0

    @property
    def upfront_fees(self) -> float:
        return self.fee_upfront + self.fee_upfront_pct * self.loan if self.is_installment else 0.0


# --------------------------------------------------------------------------- #
# 2. Lịch trả nợ & dòng tiền
# --------------------------------------------------------------------------- #
def schedule(plan: Plan) -> pd.DataFrame:
    """Lịch trả nợ theo kỳ: gốc, lãi, phí, tổng, dư nợ còn lại."""
    cols = ["Kỳ", "Gốc", "Lãi", "Phí", "Tổng trả", "Dư nợ"]
    if not plan.is_installment:
        return pd.DataFrame(columns=cols)

    n, L, r = plan.months, plan.loan, plan.rate
    rows, bal = [], L
    if plan.rate_type == "reducing" and r > 0:
        annuity = L * r / (1 - (1 + r) ** -n)
    for k in range(1, n + 1):
        if plan.rate_type == "reducing" and r > 0:
            interest = bal * r
            principal = annuity - interest
        else:  # lãi phẳng, hoặc 0%
            interest = L * r
            principal = L / n
        bal = max(bal - principal, 0.0)
        fee = plan.fee_monthly
        rows.append([k, principal, interest, fee, principal + interest + fee, bal])
    return pd.DataFrame(rows, columns=cols)


def outflows(plan: Plan) -> np.ndarray:
    """Toàn bộ tiền người mua bỏ ra, đánh chỉ số theo tháng t = 0..T."""
    if plan.is_installment:
        sch = schedule(plan)
        return np.concatenate([[plan.down + plan.upfront_fees], sch["Tổng trả"].to_numpy()])
    out = np.zeros(plan.wait_months + 1)
    out[plan.wait_months] = plan.price
    return out


def financing_cashflows(plan: Plan, cash_price: float) -> np.ndarray | None:
    """Dòng tiền 'khoản vay ngầm' so với trả thẳng: CF0 = tiền được 'cho vay', CFk = -kỳ trả."""
    if not plan.is_installment:
        return None
    sch = schedule(plan)
    cf0 = cash_price - plan.down - plan.upfront_fees
    return np.concatenate([[cf0], -sch["Tổng trả"].to_numpy()])


def irr(cf: np.ndarray | None) -> float | None:
    """IRR theo tháng. None nếu không xác định (không vay gì / dòng tiền không đổi dấu)."""
    if cf is None or len(cf) < 2 or cf[0] <= 0:
        return None
    npv = lambda r: float(np.sum(cf / (1 + r) ** np.arange(len(cf))))
    if abs(npv(0.0)) <= 1e-7 * cf[0]:  # tổng trả đúng bằng tiền vay -> lãi thực 0%
        return 0.0
    lo, hi = -0.99, 10.0
    if npv(lo) * npv(hi) > 0:
        return None
    return brentq(npv, lo, hi, xtol=1e-12)


def annualize(r_month: float | None) -> tuple[float | None, float | None]:
    """(APR danh nghĩa = r*12, EAR hiệu dụng = (1+r)^12 - 1)."""
    if r_month is None:
        return None, None
    return r_month * 12, (1 + r_month) ** 12 - 1


# --------------------------------------------------------------------------- #
# 3. Đánh giá & so sánh
# --------------------------------------------------------------------------- #
def evaluate(plan: Plan, cash_price: float, disc_annual: float = 0.05) -> dict:
    """Chỉ số của một phương án. disc_annual: lãi tiết kiệm/năm dùng làm chi phí cơ hội."""
    d = (1 + disc_annual) ** (1 / 12) - 1
    out = outflows(plan)
    pv = float(np.sum(out / (1 + d) ** np.arange(len(out))))
    r = irr(financing_cashflows(plan, cash_price))
    apr, ear = annualize(r)
    sch = schedule(plan)
    return {
        "Phương án": plan.name,
        "Tổng tiền trả": float(out.sum()),
        "Chênh lệch danh nghĩa": float(out.sum()) - cash_price,
        "Chênh lệch NPV": pv - cash_price,
        "Trả hàng tháng": float(sch["Tổng trả"].mean()) if len(sch) else 0.0,
        "Số tháng": plan.months if plan.is_installment else plan.wait_months,
        "Lãi thực/tháng": r,
        "APR": apr,
        "EAR": ear,
        "Ghi chú": (f"Phải chờ {plan.wait_months} tháng mới có hàng" if plan.wait_months else ""),
    }


def compare(plans: list[Plan], cash_price: float, disc_annual: float = 0.05) -> pd.DataFrame:
    df = pd.DataFrame([evaluate(p, cash_price, disc_annual) for p in plans])
    return df.sort_values("Chênh lệch NPV", kind="stable").reset_index(drop=True)


def quick_check(cash_price: float, down: float, monthly: float, months: int,
                fee_upfront: float = 0.0, disc_annual: float = 0.05) -> dict:
    """Chế độ '4 con số' tại cửa hàng: chỉ cần kỳ trả hàng tháng nhân viên báo."""
    cf =np.concatenate([[cash_price - down - fee_upfront], -np.full(months, monthly)])
    r = irr(cf)
    apr, ear = annualize(r)
    total = down + fee_upfront + monthly * months
    d = (1 + disc_annual) ** (1 / 12) - 1
    pv = down + fee_upfront + float(np.sum(monthly / (1 + d) ** np.arange(1, months + 1)))
    return {"payments":np.full(months, monthly), "Lãi thực/tháng": r,
            "APR": apr, "EAR": ear, "Tổng tiền trả": total,
            "Chênh lệch danh nghĩa": total - cash_price, "Chênh lệch NPV": pv - cash_price}


def flat_to_reducing(flat_monthly: float, months: int) -> float:
    """Đổi lãi phẳng/tháng sang lãi dư nợ giảm dần/tháng tương đương (cùng kỳ trả)."""
    if flat_monthly <= 0:
        return 0.0
    cf = np.concatenate([[1.0], -np.full(months, 1 / months + flat_monthly)])
    return irr(cf)


# --------------------------------------------------------------------------- #
# 4. Khả năng chi trả & stress test
# --------------------------------------------------------------------------- #
@dataclass
class Budget:
    income: float              # thu nhập ròng/tháng
    expenses: float            # chi tiêu thiết yếu/tháng
    existing_debt: float = 0.0 # các khoản trả nợ hiện có/tháng
    emergency_fund: float = 0.0


def affordability(b: Budget, new_payment: float) -> dict:
    total_debt = b.existing_debt + new_payment
    burn = b.expenses + total_debt
    return {
        "DTI": total_debt / b.income if b.income > 0 else float("inf"),
        "Dư tiền/tháng": b.income - burn,
        "Tháng chịu đựng": b.emergency_fund / burn if burn > 0 else float("inf"),
    }


# Nợ quá hạn (arrears): chậm trả từ 2 kỳ (tháng) liên tiếp trở lên — định nghĩa dùng trong
# "Over-indebtedness in Great Britain" (ISER, University of Essex, 2010, cho Bộ BIS Anh).
ARREARS_RUN = 2


def max_late_run(late_flags) -> int:
    best = cur = 0
    for f in late_flags:
        cur = cur + 1 if f else 0
        best = max(best, cur)
    return best


def stress_test(b: Budget, payments: np.ndarray, shock_pct: float = 0.0, shock_start: int = 1,
                shock_len: int = 0, late_fee: float = 0.0, late_rate: float = 0.0) -> pd.DataFrame:
    """Mô phỏng tất định theo tháng. Ưu tiên chi thiết yếu + nợ cũ, phần còn lại trả góp.
    Phần chưa trả bị phạt (phí cố định + lãi phạt trên số quá hạn) và cộng dồn sang kỳ sau."""
    cash, carry, rows = b.emergency_fund, 0.0, []
    for t, pay in enumerate(payments, start=1):
        in_shock = shock_start <= t < shock_start + shock_len
        income = b.income * (1 - shock_pct) if in_shock else b.income
        available = cash + income - b.expenses - b.existing_debt
        due = pay + carry
        paid = min(due, max(available, 0.0))
        unpaid = due - paid
        penalty = (late_fee + late_rate * unpaid) if unpaid > 1 else 0.0
        carry = unpaid + penalty
        cash = available - paid
        rows.append([t, income, due, paid, unpaid, penalty, cash, unpaid > 1])
    return pd.DataFrame(rows, columns=["Tháng", "Thu nhập", "Phải trả", "Đã trả", "Quá hạn",
                                       "Phạt", "Số dư", "Trễ hạn"])


def monte_carlo(b: Budget, payments: np.ndarray, n_sims: int = 5000, income_vol: float = 0.15,
                p_loss: float = 0.03, loss_len: int = 2, late_fee: float = 0.0,
                late_rate: float = 0.0, seed: int = 42) -> dict:
    """Thu nhập mỗi tháng ~ income*(1+N(0,vol)); mỗi tháng có xác suất p_loss mất thu nhập loss_len tháng."""
    rng = np.random.default_rng(seed)
    T = len(payments)
    cash = np.full(n_sims, b.emergency_fund, dtype=float)
    carry = np.zeros(n_sims)
    lost_left = np.zeros(n_sims, dtype=int)
    ever_late = np.zeros(n_sims, dtype=bool)
    penalties = np.zeros(n_sims)
    min_cash = cash.copy()
    run = np.zeros(n_sims, dtype=int)          # số kỳ trễ liên tiếp hiện tại
    arrears = np.zeros(n_sims, dtype=bool)     # đã từng trễ >= ARREARS_RUN kỳ liên tiếp
    for t in range(T):
        start_loss = (rng.random(n_sims) < p_loss) & (lost_left == 0)
        lost_left = np.where(start_loss, loss_len, lost_left)
        income = b.income * np.clip(1 + rng.normal(0, income_vol, n_sims), 0, None)
        income = np.where(lost_left > 0, 0.0, income)
        lost_left = np.maximum(lost_left - 1, 0)
        available = cash + income - b.expenses - b.existing_debt
        due = payments[t] + carry
        paid = np.minimum(due, np.maximum(available, 0))
        unpaid = due - paid
        late = unpaid > 1
        pen = np.where(late, late_fee + late_rate * unpaid, 0.0)
        penalties += pen
        carry = unpaid + pen
        ever_late |= late
        run = np.where(late, run + 1, 0)
        arrears |= run >= ARREARS_RUN
        cash = available - paid
        min_cash = np.minimum(min_cash, cash)
    return {
        "P(trễ hạn ≥1 kỳ)": float(ever_late.mean()),
        "P(nợ quá hạn)": float(arrears.mean()),
        "Phạt kỳ vọng": float(penalties.mean()),
        "P(còn nợ quá hạn cuối kỳ)": float((carry > 1).mean()),
        "penalties": penalties,
        "min_cash": min_cash,
    }
