# TrueCost — Lãi suất thực của mua trả góp (demo Streamlit)

Ứng dụng tính **lãi suất thực**, **so sánh phương án** và **đánh giá khả năng chi trả** khi mua hàng trả góp.

## Chạy

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
pytest -q tests                                      # 32 test (engine, FinHealth, xuất dữ liệu)
```

## Cấu trúc

```
app.py                 # Giao diện Streamlit (4 tab)
truecost/engine.py     # Toàn bộ logic tính toán, không phụ thuộc UI
truecost/export.py     # Xuất dữ liệu so sánh ra Excel/CSV
truecost/finhealth.py  # FinHealth Score: bảng điểm, quy đổi Q3/Q5, trước/sau khi mua
tests/test_engine.py   # Test engine
```

## 4 tab

| Tab | Chức năng |
|---|---|
| ⚡ Quick Check | Nhập 4–5 con số nhân viên báo → APR/EAR thật, chi phí ẩn, checklist, đổi lãi phẳng → lãi thực |
| ⚖️ So sánh | Bảng sửa trực tiếp nhiều kênh (trả thẳng, công ty tài chính 0%/có lãi, thẻ tín dụng, BNPL, tiết kiệm rồi mua) có cột Nguồn / ghi chú → xếp hạng theo NPV, biểu đồ, lịch trả nợ, **xuất Excel/CSV** |
| 🛡️ Khả năng chi trả | DTI, stress test sốc thu nhập, **FinHealth Score** trước/sau khi mua (Financial Health Network), xác suất nợ quá hạn (Monte Carlo), EAR |
| 📐 Phương pháp | Công thức IRR/APR/EAR, NPV, giới hạn |

## Kịch bản demo (~3 phút)

1. **Quick Check** (số mặc định): điện thoại 20tr, trả thẳng được giảm 1tr; trả góp "0%" trả trước 6tr,
   bảo hiểm 560k, 2.344.000đ × 6 tháng → **EAR ≈ 53%/năm**, trả thêm ~1,63tr.
2. **So sánh**: thấy thẻ tín dụng / chờ 3 tháng rẻ hơn; sửa phí trong bảng để thấy thứ hạng thay đổi.
3. **Khả năng chi trả**: chọn "Công ty tài chính 0%", kéo sốc "mất 100% thu nhập 1 tháng" → trễ 5 kỳ liên tiếp
   (nợ quá hạn); FinHealth Score 66 → 61 (Q3, Q5 giảm), xác suất nợ quá hạn ~13%.

## Lưu ý

Mọi mức phí mặc định là **giả định minh hoạ**; người dùng nhập đúng số trên hợp đồng. Không phải tư vấn tài chính.

## Nguồn dữ liệu bảng So sánh

6 dòng mặc định là **giả định minh hoạ** do nhóm đặt (ghi rõ ở cột *Nguồn / ghi chú*), chỉ dùng giá niêm yết và
mức giảm giá ở thanh bên. App không tự lấy dữ liệu từ internet. Khi dùng thật, thay bằng số trên báo giá/hợp đồng
và ghi nguồn vào cột đó — nguồn sẽ đi kèm trong file xuất.

## Xuất dữ liệu

Cuối tab So sánh có 2 nút:
- **Excel (.xlsx)** — 5 sheet: Thông tin · Giả định đầu vào · Kết quả so sánh · Lịch trả nợ · Dòng tiền theo tháng
- **CSV** — bảng kết quả (UTF-8, mở đúng tiếng Việt trong Excel)

## Điểm sức khoẻ tài chính (FinHealth Score®)

Thang điểm, điểm từng đáp án, trọng số (bằng nhau) và nhóm (0–39 / 40–79 / 80–100) theo **FinHealth Score
Toolkit (2021)** của Financial Health Network — không do nhóm tự đặt. TrueCost chỉ tính lại:
- **Q3** tiết kiệm dự phòng: số tháng trang trải → đúng các mức của FinHealth (≥6 tháng, 3–5, 1–2, 1–3 tuần, <1 tuần).
- **Q5** mức nợ: trả nợ/thu nhập ≤25% → 85, ≤50% → 40, >50% → 0 (ngưỡng quá tải nợ, *Over-indebtedness in Great
  Britain*, ISER/University of Essex 2010 cho Bộ BIS Anh).
- **Q1**: giới hạn tối đa 25 nếu sau khi trả góp thu < chi.

Rủi ro nợ quá hạn (trễ ≥2 kỳ liên tiếp, cùng nguồn ISER 2010) và EAR hiển thị riêng, không cộng vào điểm.
Lưu ý: dùng FinHealth Score cần đăng ký và đồng ý điều khoản tại finhealthnetwork.org/score.
