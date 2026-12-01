import io

import pandas as pd

from truecost.engine import Plan, compare
from truecost.export import (cashflow_table, info_table, results_table, schedules_table, to_csv,
                             to_excel)

CASH = 19_000_000
PLANS = [Plan("Trả thẳng", price=CASH),
         Plan("CTTC 0%", price=20e6, down=6e6, months=6, fee_upfront_pct=0.04, fee_monthly=11_000),
         Plan("Chờ 3 tháng", price=CASH, wait_months=3)]


def build():
    res = compare(PLANS, CASH, 0.05)
    inputs = pd.DataFrame({"Phương án": [p.name for p in PLANS]})
    return to_excel(info_table("Điện thoại", 20e6, 1e6, CASH, 0.05), inputs, results_table(res),
                    schedules_table(PLANS), cashflow_table(PLANS)), res


def test_excel_has_all_sheets_and_numbers():
    xlsx, res = build()
    book = pd.read_excel(io.BytesIO(xlsx), sheet_name=None)
    assert list(book) == ["Thông tin", "Giả định đầu vào", "Kết quả so sánh", "Lịch trả nợ",
                          "Dòng tiền theo tháng"]
    r = book["Kết quả so sánh"].set_index("Phương án")
    assert r.loc["CTTC 0%", "Hơn giá trả thẳng (đ)"] == 1_626_000
    assert abs(r.loc["CTTC 0%", "EAR"] - 0.5335) < 1e-3
    assert list(book["Kết quả so sánh"]["Hạng"]) == [1, 2, 3]
    assert len(book["Lịch trả nợ"]) == 6  # chỉ CTTC 0% là trả góp


def test_cashflows_padded_and_totals_match():
    cf = cashflow_table(PLANS)
    assert len(cf) == 7  # tháng 0..6
    assert cf["CTTC 0%"].sum() == 20_626_000
    assert cf["Chờ 3 tháng"].sum() == CASH


def test_csv_utf8_bom():
    _, res = build()
    data = to_csv(results_table(res))
    assert data.startswith(b"\xef\xbb\xbf") and "Phương án".encode() in data
