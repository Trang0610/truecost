"""TrueCost — Streamlit demo.
Chạy:  streamlit run app.py
"""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from truecost.engine import (ARREARS_RUN, Budget, Plan, affordability, compare, flat_to_reducing,
                             max_late_run, monte_carlo, outflows, quick_check, schedule, stress_test)
from truecost.finhealth import QUESTIONS, SELF_REPORTED, assess, label
from truecost.export import (cashflow_table, info_table, results_table, schedules_table, to_csv,
                             to_excel)

st.set_page_config(page_title="TrueCost", page_icon="💸", layout="wide")

RED, GREEN, AMBER, BLUE, GREY = "#d64545", "#2f9e62", "#e0a100", "#3b6fd8", "#8a8f98"


# ----------------------------- helpers ------------------------------------- #
def vnd(x: float) -> str:
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
    return f"{x:,.0f} đ".replace(",", ".")


def pct(x, digits=1) -> str:
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x * 100:.{digits}f}%"


def money_input(label, value, key=None, help=None, step=100_000):
    return float(st.number_input(label, min_value=0, value=int(value), step=step, key=key, help=help))


# ----------------------------- sidebar ------------------------------------- #
with st.sidebar:
    st.title("💸 TrueCost")
    st.caption("Lãi suất thực · So sánh phương án · Khả năng chi trả")
    product = st.text_input("Sản phẩm", "Điện thoại")
    list_price = money_input("Giá niêm yết", 20_000_000, step=500_000)
    cash_discount = money_input("Giảm giá nếu trả thẳng", 1_000_000,
                                help="Ưu đãi tiền mặt bị mất khi chọn trả góp — chi phí cơ hội thường bị bỏ qua.")
    cash_price = max(list_price - cash_discount, 0)
    st.metric("Giá trả thẳng thấp nhất", vnd(cash_price))
    savings_rate = st.slider("Lãi tiết kiệm (%/năm) — chi phí cơ hội", 0.0, 10.0, 5.0, 0.1) / 100
    st.divider()
    st.caption("⚠️ Công cụ tham khảo, không phải tư vấn tài chính. Các mức phí mặc định là "
               "**giả định minh hoạ** — hãy nhập đúng số trên hợp đồng của bạn.")

# ----------------------------- bảng so sánh (dùng chung giữa các tab) ------ #
CMP_COLUMNS = ["Phương án", "Giá áp dụng", "Trả trước", "Số tháng", "Lãi %/tháng", "Kiểu lãi",
               "Phí trả ngay (đ)", "Phí trả ngay (% khoản vay)", "Phí hàng tháng (đ)", "Chờ (tháng)",
               "Nguồn / ghi chú"]

ASSUMED = "Giả định minh hoạ"


def preset_table(list_price: float, cash_price: float) -> pd.DataFrame:
    L = list_price
    rows = [
        ["Trả thẳng (có ưu đãi)", cash_price, 0, 0, 0.0, "Phẳng", 0, 0.0, 0, 0,
         "Giá niêm yết − giảm giá trả thẳng (thanh bên)"],
        ["Công ty tài chính 0%", L, 0.3 * L, 6, 0.0, "Phẳng", 0, 4.0, 11_000, 0,
         f"{ASSUMED}: trả trước 30%, bảo hiểm 4% khoản vay, thu hộ 11k/kỳ"],
        ["Công ty tài chính có lãi", L, 0.2 * L, 12, 2.0, "Phẳng", 0, 5.0, 11_000, 0,
         f"{ASSUMED}: lãi phẳng 2%/tháng, bảo hiểm 5%, thu hộ 11k/kỳ"],
        ["Thẻ tín dụng 0% + phí chuyển đổi", L, 0, 6, 0.0, "Phẳng", 0, 2.5, 0, 0,
         f"{ASSUMED}: phí chuyển đổi 2,5% thu một lần"],
        ["Ví trả sau (BNPL)", L, 0, 4, 1.5, "Phẳng", 0, 0.0, 0, 0,
         f"{ASSUMED}: phí dịch vụ 1,5%/tháng trên số tiền ban đầu"],
        ["Tiết kiệm 3 tháng rồi mua", cash_price, 0, 0, 0.0, "Phẳng", 0, 0.0, 0, 3,
         "Trả thẳng sau 3 tháng; lãi tiết kiệm ở thanh bên"],
    ]
    return pd.DataFrame(rows, columns=CMP_COLUMNS)


def rows_to_plans(df: pd.DataFrame) -> list[Plan]:
    plans = []
    for _, r in df.dropna(subset=["Phương án"]).iterrows():
        if not str(r["Phương án"]).strip():
            continue
        g = lambda c, d=0: d if pd.isna(r[c]) else r[c]
        plans.append(Plan(
            name=str(r["Phương án"]), price=float(g("Giá áp dụng")), down=float(g("Trả trước")),
            months=int(g("Số tháng")), rate=float(g("Lãi %/tháng")) / 100,
            rate_type="reducing" if g("Kiểu lãi", "Phẳng") == "Dư nợ giảm dần" else "flat",
            fee_upfront=float(g("Phí trả ngay (đ)")), fee_upfront_pct=float(g("Phí trả ngay (% khoản vay)")) / 100,
            fee_monthly=float(g("Phí hàng tháng (đ)")), wait_months=int(g("Chờ (tháng)"))))
    return plans


# Bảng so sánh lưu trong session_state để tab khác thêm dòng vào được.
# Đổi giá niêm yết / giảm giá ở thanh bên -> dựng lại bảng mẫu theo giá mới.
_basis = (list_price, cash_price)
if st.session_state.get("cmp_basis") != _basis:
    st.session_state.cmp_basis = _basis
    st.session_state.cmp_df = preset_table(list_price, cash_price)
    st.session_state.pop("cmp_edited", None)
    st.session_state.cmp_ver = st.session_state.get("cmp_ver", 0) + 1


def add_compare_row(row: dict) -> str:
    """Thêm một dòng vào bảng so sánh, giữ nguyên các chỉnh sửa người dùng đã làm."""
    base = st.session_state.get("cmp_edited", st.session_state.cmp_df).reset_index(drop=True)
    names = set(base["Phương án"].dropna().astype(str))
    name, i = row["Phương án"], 2
    while name in names:
        name, i = f"{row['Phương án']} ({i})", i + 1
    row = {**row, "Phương án": name}
    st.session_state.cmp_df = pd.concat([base, pd.DataFrame([row], columns=CMP_COLUMNS)], ignore_index=True)
    st.session_state.pop("cmp_edited", None)
    st.session_state.cmp_ver += 1  # đổi key để bảng hiển thị dữ liệu mới
    return name


st.title(f"TrueCost — {product}")
tab_quick, tab_cmp, tab_afford, tab_method = st.tabs(
    ["⚡ Quick Check", "⚖️ So sánh phương án", "🛡️ Khả năng chi trả", "📐 Phương pháp"])


# ============================ TAB 1: QUICK CHECK =========================== #
with tab_quick:
    st.subheader("Nhập 4–5 con số nhân viên tư vấn báo → biết ngay lãi thực")
    c_in, c_out = st.columns([1, 1.3], gap="large")
    with c_in:
        q_down = money_input("Trả trước", 6_000_000, key="q_down")
        q_fee = money_input("Phí trả ngay (bảo hiểm khoản vay, hồ sơ…)", 560_000, key="q_fee", step=10_000)
        q_monthly = money_input("Số tiền trả mỗi tháng (đã gồm mọi phí)", 2_344_000, key="q_monthly", step=1_000)
        q_n = int(st.number_input("Số tháng", 1, 60, 6, key="q_n"))
        q_adv = st.number_input("Lãi suất quảng cáo (%/tháng)", 0.0, 10.0, 0.0, 0.1, key="q_adv") / 100

    q = quick_check(cash_price, q_down, q_monthly, q_n, q_fee, savings_rate)
    quick_payments = q["payments"]
    with c_out:
        adv_ear = (1 + q_adv) ** 12 - 1
        m1, m2 = st.columns(2)
        m1.metric("Lãi thực hiệu dụng (EAR)", pct(q["EAR"]),
                  delta=(f"+{(q['EAR'] - adv_ear) * 100:.1f} điểm % so với quảng cáo"
                         if q["EAR"] is not None else None), delta_color="inverse")
        m2.metric("APR (lãi danh nghĩa/năm)", pct(q["APR"]),
                  help="APR = lãi thực/tháng × 12. EAR tính cả lãi kép.")
        m3, m4 = st.columns(2)
        m3.metric("Trả nhiều hơn giá trả thẳng", vnd(q["Chênh lệch danh nghĩa"]))
        m4.metric("Chênh lệch theo NPV", vnd(q["Chênh lệch NPV"]),
                  help=f"Đã chiết khấu các kỳ trả về hôm nay với lãi tiết kiệm {savings_rate*100:.1f}%/năm.")

        if q["EAR"] is not None and q["EAR"] > adv_ear + 0.01:
            st.error(f"Quảng cáo **{q_adv*100:.1f}%/tháng**, nhưng chi phí thực tương đương vay "
                     f"**{pct(q['EAR'])}/năm**.")
        elif q["Chênh lệch danh nghĩa"] <= 0:
            st.success("Không phát sinh chi phí thêm so với trả thẳng — trả góp này thực sự 0%.")

        extra = max(q["Chênh lệch danh nghĩa"], 0)
        fig = go.Figure(go.Bar(
            x=[cash_price, cash_discount if cash_discount <= extra else extra, max(extra - cash_discount, 0)],
            y=["Giá trả thẳng", "Mất ưu đãi trả thẳng", "Phí & lãi ẩn"], orientation="h",
            marker_color=[BLUE, AMBER, RED], text=[vnd(cash_price), vnd(min(cash_discount, extra)),
                                                   vnd(max(extra - cash_discount, 0))],
            textposition="auto"))
        fig.update_layout(height=220, margin=dict(l=0, r=0, t=30, b=0), title="Tổng tiền thực trả gồm những gì",
                          xaxis_title="VND", yaxis=dict(autorange="reversed"))
        st.plotly_chart(fig, width="stretch")

    with st.expander("✅ Checklist chi phí ẩn — hỏi nhân viên trước khi ký"):
        items = {
            "Trả thẳng có được giảm giá / tặng quà không?": "Nếu có, đó là chi phí cơ hội → nhập ở 'Giảm giá nếu trả thẳng'.",
            "Có bắt buộc mua bảo hiểm khoản vay không? Bao nhiêu %?": "Cộng vào 'Phí trả ngay'.",
            "Có phí thu hộ / phí quản lý hằng tháng không?": "Phải nằm trong 'Số tiền trả mỗi tháng'.",
            "Thẻ tín dụng: phí chuyển đổi trả góp bao nhiêu %?": "Tính trên số tiền chuyển đổi, thu một lần.",
            "Trễ hạn 1 kỳ bị phạt thế nào? Lãi phạt bao nhiêu?": "Nhập ở tab Khả năng chi trả để stress test.",
            "Tất toán sớm có mất phí không?": "Ảnh hưởng nếu bạn định trả hết sớm.",
        }
        done = sum(st.checkbox(k, help=v, key=f"chk_{i}") for i, (k, v) in enumerate(items.items()))
        st.progress(done / len(items), text=f"Đã kiểm tra {done}/{len(items)} mục")

    with st.expander("🔁 Đổi Phí/lãi tính trên gốc ban đầu → lãi thực (dư nợ giảm dần)"):
        f1, f2, f3 = st.columns(3)
        flat = f1.number_input("Phí/lãi tính trên gốc ban đầu (%/tháng)", 0.0, 10.0, 2.0, 0.1) / 100
        fn = int(f2.number_input("Kỳ hạn (tháng)", 1, 60, 12))
        real = flat_to_reducing(flat, fn)
        f3.metric("Lãi dư nợ giảm dần tương đương", f"{real*100:.2f}%/tháng",
                  delta=f"×{real/flat:.2f} so với con số quảng cáo" if flat else None, delta_color="inverse")
        st.caption("Lãi phẳng tính trên **gốc ban đầu** suốt kỳ hạn, dù bạn đã trả bớt gốc — nên lãi thực "
                   "cao gần gấp đôi.")

        st.markdown("**Đưa khoản vay này vào bảng so sánh**")
        a1, a2, a3 = st.columns([1, 1, 1])
        add_price = a1.number_input("Giá áp dụng", min_value=0, value=int(list_price), step=100_000,
                                    key="flat_price", help="Mặc định = giá niêm yết (trả góp thường mất ưu đãi).")
        add_down = a2.number_input("Trả trước", min_value=0, value=0, step=100_000, key="flat_down")
        a3.write("")  # căn nút ngang hàng với ô nhập
        if a3.button("➕ Thêm vào bảng so sánh", disabled=fn < 1, width="stretch"):
            name = add_compare_row({
                "Phương án": f"Lãi phẳng {flat*100:.2f}%/tháng · {fn} tháng", "Giá áp dụng": float(add_price),
                "Trả trước": float(add_down), "Số tháng": fn, "Lãi %/tháng": round(flat * 100, 4),
                "Kiểu lãi": "Phẳng", "Phí trả ngay (đ)": 0, "Phí trả ngay (% khoản vay)": 0.0,
                "Phí hàng tháng (đ)": 0, "Chờ (tháng)": 0,
                "Nguồn / ghi chú": "Thêm từ công cụ đổi lãi phẳng (Quick Check)"})
            st.toast(f"Đã thêm “{name}” vào tab So sánh phương án", icon="✅")


# ============================ TAB 2: COMPARE =============================== #
with tab_cmp:
    st.subheader("So sánh đa kênh — quy mọi phương án về cùng một thước đo")
    st.caption("Sửa trực tiếp trong bảng (thêm/xoá dòng được). Số mặc định là **giả định minh hoạ**, "
               "không lấy từ nguồn trực tuyến — hãy thay bằng số trên báo giá/hợp đồng và ghi nguồn "
               "ở cột **Nguồn / ghi chú**.")
    edited = st.data_editor(
        st.session_state.cmp_df, key=f"cmp_editor_{st.session_state.cmp_ver}",
        num_rows="dynamic", width="stretch", hide_index=True,
        column_config={
            "Giá áp dụng": st.column_config.NumberColumn(min_value=0, step=100_000, format="localized"),
            "Trả trước": st.column_config.NumberColumn(min_value=0, step=100_000, format="localized"),
            "Số tháng": st.column_config.NumberColumn(min_value=0, max_value=60, step=1,
                                                      help="0 = trả thẳng"),
            "Lãi %/tháng": st.column_config.NumberColumn(min_value=0.0, max_value=10.0, step=0.1, format="%.2f"),
            "Kiểu lãi": st.column_config.SelectboxColumn(options=["Phẳng", "Dư nợ giảm dần"], required=True),
            "Phí trả ngay (đ)": st.column_config.NumberColumn(min_value=0, step=10_000, format="localized"),
            "Phí trả ngay (% khoản vay)": st.column_config.NumberColumn(min_value=0.0, step=0.5, format="%.1f",
                                                                       help="Bảo hiểm khoản vay, phí chuyển đổi thẻ…"),
            "Phí hàng tháng (đ)": st.column_config.NumberColumn(min_value=0, step=1_000, format="localized"),
            "Chờ (tháng)": st.column_config.NumberColumn(min_value=0, max_value=36, step=1,
                                                         help="Chỉ cho phương án tiết kiệm rồi mua (Số tháng = 0)"),
            "Nguồn / ghi chú": st.column_config.TextColumn(
                width="large", help="Ghi rõ số liệu lấy từ đâu: báo giá cửa hàng, hợp đồng, website ngân hàng…"),
        })
    st.session_state.cmp_edited = edited  # giữ lại chỉnh sửa để nút "Thêm vào bảng so sánh" không làm mất
    plans = rows_to_plans(edited)
    plan_by_name = {p.name: p for p in plans}

    if not plans:
        st.info("Thêm ít nhất một phương án.")
        res = pd.DataFrame()
    else:
        res = compare(plans, cash_price, savings_rate)
        best, worst = res.iloc[0], res.iloc[-1]
        b1, b2, b3 = st.columns(3)
        b1.metric(f"✅ Rẻ nhất: {best['Phương án']}", vnd(best["Chênh lệch NPV"]),
                  help="Chi phí thêm so với trả thẳng, đã chiết khấu (NPV). Âm = rẻ hơn trả thẳng.")
        b2.metric(f"⚠️ Đắt nhất: {worst['Phương án']}", vnd(worst["Chênh lệch NPV"]))
        b3.metric("Chọn sai phương án mất thêm", vnd(worst["Chênh lệch NPV"] - best["Chênh lệch NPV"]))

        show = pd.DataFrame({
            "Phương án": res["Phương án"],
            "Tổng tiền trả": res["Tổng tiền trả"].map(vnd),
            "Hơn giá trả thẳng": res["Chênh lệch danh nghĩa"].map(vnd),
            "Chênh lệch NPV": res["Chênh lệch NPV"].map(vnd),
            "Trả/tháng": res["Trả hàng tháng"].map(lambda x: vnd(x) if x else "—"),
            "Số tháng": res["Số tháng"],
            "APR": res["APR"].map(pct),
            "EAR": res["EAR"].map(pct),
            "Ghi chú": res["Ghi chú"],
        })
        st.dataframe(show, hide_index=True, width="stretch")

        g1, g2 = st.columns(2)
        colors = [GREEN if v <= 0 else (AMBER if v < 0.05 * cash_price else RED) for v in res["Chênh lệch NPV"]]
        fig = go.Figure(go.Bar(x=res["Chênh lệch NPV"], y=res["Phương án"], orientation="h",
                               marker_color=colors, text=res["Chênh lệch NPV"].map(vnd), textposition="auto"))
        fig.update_layout(title="Chi phí thêm so với trả thẳng (NPV)", height=360,
                          margin=dict(l=0, r=0, t=40, b=0), yaxis=dict(autorange="reversed"))
        g1.plotly_chart(fig, width="stretch")

        fig2 = go.Figure()
        for p in plans:
            cum = np.cumsum(outflows(p))
            fig2.add_trace(go.Scatter(x=list(range(len(cum))), y=cum, mode="lines+markers", name=p.name,
                                      line_shape="hv"))
        fig2.add_hline(y=cash_price, line_dash="dash", line_color=GREY, annotation_text="Giá trả thẳng")
        fig2.update_layout(title="Tiền đã bỏ ra cộng dồn theo tháng", height=360, xaxis_title="Tháng",
                           margin=dict(l=0, r=0, t=40, b=0), legend=dict(orientation="h", y=-0.25))
        g2.plotly_chart(fig2, width="stretch")

        inst = [p.name for p in plans if p.is_installment]
        if inst:
            pick = st.selectbox("Xem lịch trả nợ", inst)
            sch = schedule(plan_by_name[pick])
            st.dataframe(sch.style.format({c: "{:,.0f}" for c in sch.columns if c != "Kỳ"}),
                         hide_index=True, width="stretch")

        # ---------- Xuất dữ liệu ----------
        st.markdown("**📥 Xuất dữ liệu so sánh**")
        results_out = results_table(res)
        inputs_out = edited.dropna(subset=["Phương án"]).reset_index(drop=True)
        xlsx = to_excel(info_table(product, list_price, cash_discount, cash_price, savings_rate),
                        inputs_out, results_out, schedules_table(plans), cashflow_table(plans))
        stamp = pd.Timestamp.now().strftime("%Y%m%d_%H%M")
        d1, d2 = st.columns(2)
        d1.download_button("⬇️ Tải Excel đầy đủ (.xlsx)", xlsx, file_name=f"truecost_so_sanh_{stamp}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           width="stretch",
                           help="5 sheet: Thông tin · Giả định đầu vào · Kết quả so sánh · Lịch trả nợ · "
                                "Dòng tiền theo tháng")
        d2.download_button("⬇️ Tải kết quả (.csv)", to_csv(results_out), file_name=f"truecost_ket_qua_{stamp}.csv",
                           mime="text/csv", width="stretch")


# ============================ TAB 3: AFFORDABILITY ========================= #
with tab_afford:
    st.subheader("Mua được không — và nếu có biến cố thì sao?")
    sources = ["Kết quả Quick Check"] + [p.name for p in plans if p.is_installment]
    src = st.selectbox("Khoản trả góp cần đánh giá", sources,
                       index=1 if len(sources) > 1 else 0)
    if src == "Kết quả Quick Check":
        payments, upfront, ear = quick_payments, q_down + q_fee, q["EAR"]
    else:
        p = plan_by_name[src]
        payments = schedule(p)["Tổng trả"].to_numpy()
        upfront = p.down + p.upfront_fees
        ear = res.loc[res["Phương án"] == src, "EAR"].iloc[0]
        ear = None if pd.isna(ear) else ear

    a1, a2 = st.columns([1, 1.6], gap="large")
    with a1:
        st.markdown("**Ngân sách hàng tháng**")
        income = money_input("Thu nhập ròng/tháng", 10_000_000, key="inc")
        expenses = money_input("Chi tiêu thiết yếu/tháng", 6_500_000, key="exp")
        existing = money_input("Các khoản trả nợ đang có/tháng", 0, key="debt")
        fund = money_input("Quỹ dự phòng hiện có", 10_000_000, key="fund")
        from_fund = st.checkbox(f"Trả trước + phí ({vnd(upfront)}) lấy từ quỹ", True)
        st.markdown("**Điều khoản trễ hạn** (xem hợp đồng)")
        late_fee = money_input("Phí phạt mỗi kỳ trễ", 150_000, key="lf", step=10_000)
        late_rate = st.number_input("Lãi phạt (%/tháng trên số quá hạn)", 0.0, 10.0, 3.0, 0.5) / 100

    fund_after = max(fund - upfront, 0) if from_fund else fund
    budget = Budget(income, expenses, existing, fund_after)
    aff = affordability(budget, float(np.mean(payments)))

    with a2:
        k1, k2, k3 = st.columns(3)
        dti = aff["DTI"]
        k1.metric("DTI (nợ / thu nhập)", pct(dti),
                  help="Tổng tiền trả nợ hằng tháng / thu nhập ròng. Ngưỡng quá tải nợ ISER/BIS 2010: >25% (nợ tín chấp), >50% (mọi khoản nợ).")
        k2.metric("Dư tiền mỗi tháng", vnd(aff["Dư tiền/tháng"]))
        k3.metric("Đệm khi mất thu nhập", f"{aff['Tháng chịu đựng']:.1f} tháng",
                  help="Quỹ dự phòng (sau khi trả trước) / (chi thiết yếu + toàn bộ khoản trả nợ).")

        st.markdown("**Kịch bản sốc thu nhập**")
        s1, s2, s3 = st.columns(3)
        shock = s1.slider("Thu nhập giảm", 0, 100, 100, 10, format="%d%%") / 100
        sh_start = s2.slider("Từ tháng", 1, max(len(payments), 2), min(2, len(payments)))
        sh_len = s3.slider("Kéo dài (tháng)", 0, 6, 1)
        stt = stress_test(budget, payments, shock, sh_start, sh_len, late_fee, late_rate)

        fig = go.Figure()
        fig.add_bar(x=stt["Tháng"], y=stt["Đã trả"], name="Đã trả", marker_color=BLUE)
        fig.add_bar(x=stt["Tháng"], y=stt["Quá hạn"], name="Quá hạn (gồm phạt cộng dồn)", marker_color=RED)
        fig.add_scatter(x=stt["Tháng"], y=stt["Số dư"], name="Số dư tiền mặt", mode="lines+markers",
                        line=dict(color=GREEN))
        fig.add_hline(y=0, line_color=GREY)
        fig.update_layout(barmode="stack", height=320, margin=dict(l=0, r=0, t=10, b=0),
                          xaxis_title="Tháng", legend=dict(orientation="h", y=-0.3))
        st.plotly_chart(fig, width="stretch")
        n_late = int(stt["Trễ hạn"].sum())
        run = max_late_run(stt["Trễ hạn"])
        if n_late:
            msg = (f"Kịch bản này: trễ **{n_late} kỳ**, tổng phạt **{vnd(stt['Phạt'].sum())}**, "
                   f"còn quá hạn cuối kỳ **{vnd(stt['Quá hạn'].iloc[-1])}**.")
            if run >= ARREARS_RUN:
                msg += f" Trễ **{run} kỳ liên tiếp** → rơi vào **nợ quá hạn** (≥ {ARREARS_RUN} kỳ liên tiếp)."
            st.warning(msg)
        else:
            st.success("Kịch bản này: không trễ kỳ nào.")

    # ---------------- Điểm sức khoẻ tài chính (FinHealth Score) ----------------
    st.divider()
    st.markdown("### 📋 Điểm sức khoẻ tài chính — FinHealth Score®")
    st.caption("Thang điểm, điểm từng đáp án và trọng số (bằng nhau) theo **FinHealth Score Toolkit** của "
               "Financial Health Network. TrueCost chỉ tính lại **Q3** (tiết kiệm dự phòng) và **Q5** (mức nợ) "
               "từ số liệu ở trên, và giới hạn **Q1** nếu thu không đủ chi sau khi trả góp.")
    f1, f2 = st.columns([1, 1.25], gap="large")
    with f1:
        st.markdown("**Trả lời 6 câu về tình hình hiện tại** (câu trả lời mẫu, hãy chọn lại)")
        defaults = {"Q1": 75, "Q2": 100, "Q4": 50, "Q6": 60, "Q7": 25, "Q8": 65}
        answers = {}
        for q in SELF_REPORTED:
            pillar, text, opts = QUESTIONS[q]
            names = [o for o, _ in opts]
            idx = next(i for i, (_, p) in enumerate(opts) if p == defaults[q])
            pick = st.selectbox(f"{q} · {text}", names, index=idx, key=f"fh_{q}")
            answers[q] = dict(opts)[pick]

    upfront_paid = upfront if from_fund else 0.0
    fh = assess(answers, income, expenses, existing, fund, float(np.mean(payments)), upfront_paid)
    with f2:
        b, a = fh["before"], fh["after"]
        m1, m2 = st.columns(2)
        m1.metric("Trước khi mua", f"{b['score']:.0f}/100", help=b["tier"])
        m2.metric("Sau khi mua", f"{a['score']:.0f}/100", delta=f"{fh['delta']:+.1f} điểm",
                  help=a["tier"])
        tier_color = {"Khoẻ mạnh tài chính": "success", "Tạm xoay xở": "warning",
                      "Dễ tổn thương tài chính": "error"}
        getattr(st, tier_color[a["tier"]])(
            f"Sau khi mua: **{a['tier']}** (trước: {b['tier']}). "
            + (f"Khoản trả góp làm thay đổi: {', '.join(fh['changed'])}." if fh["changed"]
               else "Khoản trả góp không làm đổi chỉ báo nào."))

        rows = []
        for q, (pillar, text, _) in QUESTIONS.items():
            src = "Tự trả lời" if q in SELF_REPORTED else "TrueCost"
            if q == "Q1":
                src = "Tự trả lời*"
            rows.append({"Câu": q, "Trụ cột": pillar, "Trước": b["points"][q], "Sau": a["points"][q],
                         "Đáp án sau khi mua": label(q, a["points"][q]), "Nguồn": src})
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        st.caption(f"Q3: trang trải được {fh['months_before']:.2f} → {fh['months_after']:.2f} tháng · "
                   f"Q5: trả nợ/thu nhập {fh['dsti_after']*100:.1f}% sau khi mua "
                   "(ranh giới 25% và 50% theo bộ chỉ báo quá tải nợ ISER/BIS 2010) · "
                   "Nhóm: 0–39 Dễ tổn thương · 40–79 Tạm xoay xở · 80–100 Khoẻ mạnh. "
                   "\\* Q1 bị giới hạn tối đa 25 nếu sau khi trả góp thu < chi.")

    # ---------------- Chi phí và rủi ro (hiển thị riêng, không cộng vào điểm) ----------------
    st.divider()
    st.markdown("**🎲 Rủi ro nợ quá hạn — Monte Carlo** (thu nhập dao động ngẫu nhiên + xác suất mất thu nhập). "
                "Hiển thị riêng, không cộng vào FinHealth Score.")
    mc1, mc2, mc3, mc4 = st.columns(4)
    vol = mc1.slider("Độ dao động thu nhập", 0, 50, 15, 5, format="%d%%") / 100
    p_loss = mc2.slider("Xác suất mất thu nhập mỗi tháng", 0.0, 20.0, 3.0, 0.5, format="%.1f%%") / 100
    loss_len = mc3.slider("Mỗi lần mất thu nhập kéo dài (tháng)", 1, 6, 2)
    n_sims = mc4.select_slider("Số lần mô phỏng", [1000, 5000, 10000], 5000)
    mc = monte_carlo(budget, payments, n_sims, vol, p_loss, loss_len, late_fee, late_rate)

    r1, r2, r3 = st.columns([1, 1, 1.2])
    with r1:
        st.metric(f"Xác suất nợ quá hạn (≥ {ARREARS_RUN} kỳ liên tiếp)", pct(mc["P(nợ quá hạn)"]),
                  help="Định nghĩa nợ quá hạn theo 'Over-indebtedness in Great Britain' (ISER, 2010).")
        st.metric("Xác suất trễ ít nhất 1 kỳ", pct(mc["P(trễ hạn ≥1 kỳ)"]))
        st.metric("Tiền phạt kỳ vọng", vnd(mc["Phạt kỳ vọng"]))
    with r2:
        h = go.Figure(go.Histogram(x=mc["min_cash"], nbinsx=40, marker_color=BLUE))
        h.add_vline(x=0, line_color=RED, line_dash="dash")
        h.update_layout(title="Số dư thấp nhất (mô phỏng)", height=300,
                        margin=dict(l=0, r=0, t=40, b=0), xaxis_title="VND", showlegend=False)
        st.plotly_chart(h, width="stretch")
    with r3:
        st.metric("Chi phí vốn của khoản này (EAR)", pct(ear) if ear is not None else "—",
                  help="Lãi thực quy năm — thước đo giá của khoản vay, không phải sức khoẻ tài chính.")
        st.metric("Lãi tiết kiệm của bạn (để so sánh)", pct(savings_rate))
        st.caption("Ba con số cần đọc cùng nhau trước khi ký: **FinHealth sau khi mua** (trả nổi không), "
                   "**xác suất nợ quá hạn** (rủi ro), **EAR** (đắt hay rẻ).")


# ============================ TAB 4: METHOD ================================ #
with tab_method:
    st.subheader("Cách TrueCost tính")
    st.markdown("**1. Coi trả góp là một khoản vay ngầm so với trả thẳng.** Hôm nay bạn \"được cho vay\" "
                "phần tiền không phải bỏ ra so với giá trả thẳng thấp nhất, sau đó trả lại bằng các kỳ góp:")
    st.latex(r"CF_0 = P_{\text{trả thẳng}} - \text{Trả trước} - \text{Phí trả ngay},\qquad CF_k = -\text{Kỳ trả}_k")
    st.markdown("**2. Lãi thực** là IRR của dòng tiền trên (giải bằng Brent):")
    st.latex(r"\sum_{k=0}^{n}\frac{CF_k}{(1+r)^k}=0,\quad APR = 12r,\quad EAR=(1+r)^{12}-1")
    st.markdown("**3. Chi phí cơ hội:** mọi khoản chi được chiết khấu về hiện tại bằng lãi tiết kiệm "
                r"$d$ của người dùng: $\text{NPV} = \sum_t \frac{\text{Chi}_t}{(1+d)^t} - P_{\text{trả thẳng}}$. "
                "Nhờ đó so sánh được cả phương án *tiết kiệm rồi mua*.")
    st.markdown("**4. Lãi phẳng vs dư nợ giảm dần:** kỳ trả lãi phẳng $= L(1/n + r_f)$; "
                "lãi thực là IRR của dòng tiền đó — xấp xỉ $\\tfrac{2n}{n+1} r_f$.")
    st.markdown("**5. Khả năng chi trả:** DTI = tổng trả nợ / thu nhập; số tháng chịu đựng = quỹ dự phòng / "
                "(chi thiết yếu + trả nợ). Stress test mô phỏng từng tháng: ưu tiên chi thiết yếu, phần trả góp "
                "thiếu bị phạt (phí cố định + lãi phạt) và cộng dồn sang kỳ sau. Monte Carlo lặp lại với thu nhập "
                "ngẫu nhiên và biến cố mất thu nhập.")
    st.markdown("**6. Điểm sức khoẻ tài chính — FinHealth Score® (Financial Health Network):** 8 câu hỏi, "
                "mỗi đáp án có điểm cố định; điểm = trung bình 8 câu (trọng số bằng nhau); "
                "0–39 Dễ tổn thương · 40–79 Tạm xoay xở · 80–100 Khoẻ mạnh. TrueCost tính lại sau khi mua:")
    st.markdown("- **Q3 tiết kiệm dự phòng:** số tháng = quỹ còn lại / (chi thiết yếu + trả nợ); "
                "≥6 tháng = 100 · 3–5 tháng = 75 · 1–2 tháng = 50 · 1–3 tuần = 25 · dưới 1 tuần = 0 "
                "(đúng các mức của FinHealth).\n"
                "- **Q5 mức nợ:** không nợ = 100 · trả nợ ≤ 25% thu nhập = 85 · ≤ 50% = 40 · > 50% = 0. "
                "Ranh giới 25%/50% theo bộ chỉ báo quá tải nợ của *Over-indebtedness in Great Britain* "
                "(ISER, University of Essex, 2010, cho Bộ BIS Anh).\n"
                "- **Q1 chi so với thu:** nếu sau khi trả góp thu < chi, điểm tối đa 25.\n"
                "- Các câu còn lại do người dùng tự trả lời.")
    st.markdown("**7. Rủi ro và chi phí, hiển thị riêng:** nợ quá hạn = trễ ≥ 2 kỳ liên tiếp (định nghĩa ISER 2010), "
                "xác suất ước lượng bằng Monte Carlo; EAR là giá của khoản vay. Hai chỉ số này không cộng vào điểm.")
    st.info("Giới hạn: phí thực tế khác nhau theo đơn vị và thay đổi theo thời gian, nên người dùng tự nhập "
            "theo hợp đồng. Kết quả mang tính tham khảo, không phải tư vấn tài chính.")
