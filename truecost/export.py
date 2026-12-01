"""Xuất dữ liệu so sánh phương án ra Excel / CSV."""
from __future__ import annotations

import io
from datetime import datetime

import numpy as np
import pandas as pd

from .engine import Plan, outflows, schedule

RESULT_COLUMNS = {
    "Phương án": "Phương án",
    "Tổng tiền trả": "Tổng tiền trả (đ)",
    "Chênh lệch danh nghĩa": "Hơn giá trả thẳng (đ)",
    "Chênh lệch NPV": "Chênh lệch NPV (đ)",
    "Trả hàng tháng": "Trả bình quân/tháng (đ)",
    "Số tháng": "Số tháng",
    "Lãi thực/tháng": "Lãi thực/tháng",
    "APR": "APR",
    "EAR": "EAR",
    "Ghi chú": "Ghi chú",
}


def results_table(res: pd.DataFrame) -> pd.DataFrame:
    """Bảng kết quả dạng số thô (không định dạng chữ), kèm thứ hạng."""
    out = res[list(RESULT_COLUMNS)].rename(columns=RESULT_COLUMNS).copy()
    out.insert(0, "Hạng", range(1, len(out) + 1))
    return out


def schedules_table(plans: list[Plan]) -> pd.DataFrame:
    frames = []
    for p in plans:
        if p.is_installment:
            s = schedule(p)
            s.insert(0, "Phương án", p.name)
            frames.append(s)
    cols = ["Phương án", "Kỳ", "Gốc", "Lãi", "Phí", "Tổng trả", "Dư nợ"]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=cols)


def cashflow_table(plans: list[Plan]) -> pd.DataFrame:
    """Tiền bỏ ra theo từng tháng (tháng 0 = hôm nay), mỗi phương án một cột."""
    flows = {p.name: outflows(p) for p in plans}
    T = max((len(v) for v in flows.values()), default=0)
    df = pd.DataFrame({"Tháng": range(T)})
    for name, v in flows.items():
        df[name] = np.pad(v, (0, T - len(v)))
    return df


def info_table(product: str, list_price: float, cash_discount: float, cash_price: float,
               savings_rate: float) -> pd.DataFrame:
    rows = [
        ("Sản phẩm", product),
        ("Giá niêm yết (đ)", list_price),
        ("Giảm giá nếu trả thẳng (đ)", cash_discount),
        ("Giá trả thẳng thấp nhất (đ)", cash_price),
        ("Lãi tiết kiệm dùng tính NPV (%/năm)", savings_rate * 100),
        ("Thời điểm xuất", datetime.now().strftime("%d/%m/%Y %H:%M")),
        ("Nguồn dữ liệu", "Bảng mẫu trong app là giả định minh hoạ; người dùng chỉnh theo báo giá/hợp đồng. "
                          "Nguồn từng dòng xem cột 'Nguồn / ghi chú' ở sheet Giả định đầu vào."),
        ("Cách tính", "Lãi thực = IRR của dòng tiền so với giá trả thẳng; APR = 12 × r; EAR = (1 + r)^12 − 1; "
                      "Chênh lệch NPV chiết khấu theo lãi tiết kiệm."),
        ("Lưu ý", "Công cụ tham khảo, không phải tư vấn tài chính."),
    ]
    return pd.DataFrame(rows, columns=["Mục", "Giá trị"])


def to_excel(info: pd.DataFrame, inputs: pd.DataFrame, results: pd.DataFrame,
             schedules: pd.DataFrame, cashflows: pd.DataFrame) -> bytes:
    buf = io.BytesIO()
    sheets = {"Thông tin": info, "Giả định đầu vào": inputs, "Kết quả so sánh": results,
              "Lịch trả nợ": schedules, "Dòng tiền theo tháng": cashflows}
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for name, df in sheets.items():
            df.to_excel(xw, sheet_name=name, index=False)
            ws = xw.sheets[name]
            ws.freeze_panes = "A2"
            for j, col in enumerate(df.columns, start=1):
                letter = ws.cell(row=1, column=j).column_letter
                width = max([len(str(col))] + [len(str(v)) for v in df[col].head(200)])
                ws.column_dimensions[letter].width = min(max(10, width + 2), 60)
                if col in ("Lãi thực/tháng", "APR", "EAR"):
                    fmt = "0.00%"
                elif pd.api.types.is_numeric_dtype(df[col]) and col not in ("Hạng", "Kỳ", "Tháng", "Số tháng"):
                    fmt = "#,##0" if "%" not in str(col) else "0.00"
                else:
                    continue
                for r in range(2, len(df) + 2):
                    ws.cell(row=r, column=j).number_format = fmt
    return buf.getvalue()


def to_csv(results: pd.DataFrame) -> bytes:
    # utf-8-sig để Excel mở đúng tiếng Việt
    return results.to_csv(index=False).encode("utf-8-sig")
