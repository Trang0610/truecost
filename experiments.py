"""Tái tạo toàn bộ số liệu thực nghiệm ở Chương 6 của báo cáo TrueCost.
Chạy:  python experiments.py   (từ thư mục gốc của dự án)
Kết quả: ket_qua_thuc_nghiem/results.json và kb2.csv
"""
import json, os, time
import numpy as np, pandas as pd
from truecost.engine import *
from truecost.finhealth import assess, q3_points, q5_points
OUT = {}
os.makedirs("ket_qua_thuc_nghiem", exist_ok=True)
L, DISC, CASH = 20e6, 0.05, 19e6
d = (1 + DISC) ** (1/12) - 1
# ---- KB1 quick check
q = quick_check(CASH, 6e6, 2_344_000, 6, 560_000, DISC)
OUT["kb1"] = {k: v for k, v in q.items() if k != "payments"}
cf0 = CASH - 6e6 - 560_000
trial = []
for r in [0.02, 0.03, 0.035, 0.036, 0.0362, 0.03627, 0.037, 0.04]:
    pv = sum(2_344_000 / (1 + r) ** k for k in range(1, 7))
    trial.append((r, pv, pv - cf0))
OUT["kb1_trial"] = trial
OUT["kb1_cf0"] = cf0
OUT["kb1_pv_payments"] = sum(2_344_000 / (1 + d) ** k for k in range(1, 7))
OUT["d_month"] = d
# ---- KB2 six channels (preset)
plans = [Plan("Trả thẳng (có ưu đãi)", CASH),
         Plan("Công ty tài chính 0%", L, 0.3*L, 6, 0, "flat", 0, 0.04, 11_000),
         Plan("Công ty tài chính có lãi", L, 0.2*L, 12, 0.02, "flat", 0, 0.05, 11_000),
         Plan("Thẻ tín dụng 0% + phí chuyển đổi", L, 0, 6, 0, "flat", 0, 0.025, 0),
         Plan("Ví trả sau (BNPL)", L, 0, 4, 0.015, "flat", 0, 0, 0),
         Plan("Tiết kiệm 3 tháng rồi mua", CASH, wait_months=3)]
res = compare(plans, CASH, DISC)
res.to_csv("ket_qua_thuc_nghiem/kb2.csv", index=False)
OUT["kb2"] = res.drop(columns=["Ghi chú"]).to_dict("records")
OUT["kb2_sched"] = {p.name: schedule(p).round(0).to_dict("records") for p in plans if p.is_installment}
OUT["kb2_upfront"] = {p.name: (p.down, p.upfront_fees, p.loan) for p in plans}
# sensitivity: savings rate 0..10 ranking
sens = {}
for s in [0.0, 0.05, 0.10]:
    r_ = compare(plans, CASH, s)
    sens[s] = list(zip(r_["Phương án"], r_["Chênh lệch NPV"].round(0)))
OUT["kb2_sens_disc"] = sens
# ---- KB3 affordability (plan CTTC 0%)
p = plans[1]
pay = schedule(p)["Tổng trả"].to_numpy(); up = p.down + p.upfront_fees
fund = 10e6; b = Budget(10e6, 6.5e6, 0, max(fund - up, 0))
OUT["kb3_aff"] = affordability(b, float(pay.mean()))
OUT["kb3_pay"] = float(pay.mean()); OUT["kb3_up"] = up
st_ = stress_test(b, pay, 1.0, 2, 1, 150_000, 0.03)
OUT["kb3_stress"] = st_.round(0).to_dict("records")
OUT["kb3_stress_sum"] = {"late": int(st_["Trễ hạn"].sum()), "run": max_late_run(st_["Trễ hạn"]),
                         "pen": float(st_["Phạt"].sum()), "end": float(st_["Quá hạn"].iloc[-1])}
st0 = stress_test(b, pay, 0, 2, 0, 150_000, 0.03)
OUT["kb3_stress_noshock_late"] = int(st0["Trễ hạn"].sum())
t0 = time.time()
mc = monte_carlo(b, pay, 5000, 0.15, 0.03, 2, 150_000, 0.03)
OUT["kb3_mc_time"] = time.time() - t0
OUT["kb3_mc"] = {k: v for k, v in mc.items() if not isinstance(v, np.ndarray)}
OUT["kb3_mc_mincash_neg"] = float((mc["min_cash"] < 0).mean())
# MC stability across seeds
OUT["kb3_mc_seeds"] = [monte_carlo(b, pay, 5000, 0.15, 0.03, 2, 150_000, 0.03, seed=s)["P(nợ quá hạn)"] for s in range(1, 11)]
# MC sensitivity to p_loss
OUT["kb3_mc_ploss"] = [(pl, monte_carlo(b, pay, 5000, 0.15, pl, 2, 150_000, 0.03)["P(nợ quá hạn)"]) for pl in [0, 0.01, 0.03, 0.05, 0.10]]
# MC by plan
OUT["kb3_mc_plans"] = {}
for pp in plans:
    if pp.is_installment:
        py = schedule(pp)["Tổng trả"].to_numpy(); u = pp.down + pp.upfront_fees
        bb = Budget(10e6, 6.5e6, 0, max(fund - u, 0))
        m = monte_carlo(bb, py, 5000, 0.15, 0.03, 2, 150_000, 0.03)
        fh = assess({"Q1":75,"Q2":100,"Q4":50,"Q6":60,"Q7":25,"Q8":65}, 10e6, 6.5e6, 0, fund, float(py.mean()), u)
        OUT["kb3_mc_plans"][pp.name] = {"pay": float(py.mean()), "up": u, "dti": float(py.mean())/10e6,
            "months_after": fh["months_after"], "fh_after": fh["after"]["score"], "changed": fh["changed"],
            "p_arrears": m["P(nợ quá hạn)"], "p_late": m["P(trễ hạn ≥1 kỳ)"], "pen": m["Phạt kỳ vọng"]}
fh = assess({"Q1":75,"Q2":100,"Q4":50,"Q6":60,"Q7":25,"Q8":65}, 10e6, 6.5e6, 0, fund, float(pay.mean()), up)
OUT["kb3_fh"] = {k: (v if not isinstance(v, dict) else {kk: vv for kk, vv in v.items()}) for k, v in fh.items()}
# FinHealth sensitivity to fund
OUT["kb3_fh_fund"] = []
for F in [5e6, 10e6, 20e6, 30e6, 60e6]:
    f = assess({"Q1":75,"Q2":100,"Q4":50,"Q6":60,"Q7":25,"Q8":65}, 10e6, 6.5e6, 0, F, float(pay.mean()), up)
    OUT["kb3_fh_fund"].append((F, f["months_before"], f["months_after"], f["before"]["score"], f["after"]["score"]))
# income sensitivity
OUT["kb3_fh_income"] = []
for I in [7e6, 8e6, 9e6, 10e6, 12e6, 15e6]:
    f = assess({"Q1":75,"Q2":100,"Q4":50,"Q6":60,"Q7":25,"Q8":65}, I, 6.5e6, 0, fund, float(pay.mean()), up)
    OUT["kb3_fh_income"].append((I, f["dsti_after"], f["surplus_after"], f["after"]["points"]["Q1"], f["after"]["points"]["Q5"], f["after"]["score"]))
# ---- KB4 flat
r4 = flat_to_reducing(0.02, 12)
OUT["kb4"] = {"r": r4, "apr": r4*12, "ear": (1+r4)**12-1, "pay": 10e6*(1/12+0.02)}
OUT["kb4_trial"] = [(r, sum(10e6*(1/12+0.02)/(1+r)**k for k in range(1,13))) for r in [0.02, 0.03, 0.034, 0.03475, 0.035]]
OUT["kb4_ratio_n"] = [(n, flat_to_reducing(0.02, n), flat_to_reducing(0.02, n)/0.02, 2*n/(n+1)) for n in [3, 6, 12, 24, 36]]
# ---- KB1 sensitivity: fee and discount
OUT["kb1_sens"] = []
for disc in [0, 500_000, 1_000_000]:
    for fee in [0, 560_000]:
        qq = quick_check(L - disc, 6e6, 14e6/6 + 11_000, 6, fee, DISC)
        OUT["kb1_sens"].append((disc, fee, qq["Lãi thực/tháng"], qq["EAR"], qq["Chênh lệch danh nghĩa"]))
json.dump(OUT, open("ket_qua_thuc_nghiem/results.json", "w"), ensure_ascii=False, indent=1, default=float)
print("KB1: lãi thực/tháng %.4f%%, EAR %.1f%%, trả thêm %s đ, ΔNPV %s đ" % (OUT["kb1"]["Lãi thực/tháng"]*100, OUT["kb1"]["EAR"]*100, f'{OUT["kb1"]["Chênh lệch danh nghĩa"]:,.0f}', f'{OUT["kb1"]["Chênh lệch NPV"]:,.0f}'))
print("KB2:"); print(res[["Phương án", "Chênh lệch NPV", "EAR"]].to_string(index=False))
print("KB3: stress", OUT["kb3_stress_sum"], "| MC", {k: round(v, 4) for k, v in OUT["kb3_mc"].items()})
print("KB3: FinHealth %.3f -> %.3f" % (OUT["kb3_fh"]["before"]["score"], OUT["kb3_fh"]["after"]["score"]))
print("KB4: lãi thực/tháng %.4f%%, EAR %.1f%%" % (OUT["kb4"]["r"]*100, OUT["kb4"]["ear"]*100))
print("Đã lưu ket_qua_thuc_nghiem/results.json")
