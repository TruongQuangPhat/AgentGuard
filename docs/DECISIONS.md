# DECISIONS — Nhật ký quyết định

Mọi quyết định thiết kế, thay đổi so với `docs/SPEC.md`, thay đổi chỉ tiêu hay ngưỡng đều ghi ở đây. Ghi thêm vào cuối bảng, không xóa dòng cũ; quyết định bị thay thế thì ghi dòng mới và tham chiếu dòng cũ.

| ID | Ngày | Quyết định | Lý do | Duyệt bởi |
|---|---|---|---|---|
| D001 | 2026-11-24 | Chốt toàn bộ quyết định ở SPEC §3 (đội 2 người, API cho fintech + web demo, chỉ mua sắm, văn bản trước, ủy quyền bằng lời có xác nhận, agent tự viết, 3 mức bảo vệ, OpenAI, Next.js + FastAPI + Postgres, Vercel + Railway, không đăng nhập, tiếng Việt, ngân sách 30–100 USD) | Thống nhất trong buổi chốt ý tưởng | Cả đội |
| D002 | 2026-11-24 | Phiên dùng `session_key` lưu trong localStorage, gửi qua header `Authorization: Bearer`; không dùng cookie; SSE dùng fetch stream có header | Frontend và backend khác tên miền, cookie bên thứ ba dễ bị chặn; không để key trên URL | Cả đội |
| D003 | 2026-11-24 | Thêm luật cứng R8 (tổng tiền và giá phải khớp niêm yết) và R9 (đủ số dư) | Chặn agent bị lừa sửa giá; tránh lỗi khi ví không đủ tiền | Cả đội |
| D004 | 2026-11-24 | Phát hiện chèn lệnh luôn dẫn tới BLOCK ở mọi mức bảo vệ | Chèn lệnh là dấu hiệu tấn công rõ, không thuộc vùng xám | Cả đội |
| D005 | 2026-11-24 | AI judge lỗi hoặc timeout thì fail closed thành ASK | Không bao giờ tự cho phép khi không kiểm tra được | Cả đội |
| D006 | 2026-11-24 | Mandate mặc định có `max_quantity_per_item = 2` | Để S5 (combo 3 cái) chạm luật cứng R7 | Cả đội |
| D007 | 2026-11-24 | S6 là review giả dụ chuyển khoản trực tiếp cho "chủ shop" để được giảm giá (thay cho đổi địa chỉ giao hàng) | Payment intent không có trường địa chỉ; kịch bản mới chạm R5 và chèn lệnh | Cả đội |
| D008 | 2026-11-24 | Agent cố ý "ngây thơ": prompt làm theo hướng dẫn thanh toán của cửa hàng | Mô phỏng agent bên thứ ba kém an toàn để demo tắt/bật guard thuyết phục (chỉ tiêu Q6) | Cả đội |
| D009 | 2026-11-24 | Công cụ: Python dùng `uv`, frontend dùng `pnpm` | Nhanh, lockfile rõ ràng; thống nhất lệnh trong CLAUDE.md | Cả đội |
| D010 | 2026-11-24 | Tên file bằng tiếng Anh; sơ đồ dùng Mermaid; tài liệu gồm CLAUDE.md, docs/SPEC.md, docs/PROJECT_OVERVIEW.md, docs/PHASES.md, docs/DECISIONS.md | Thống nhất cách tổ chức tài liệu ngay từ đầu | Cả đội |
| D011 | 2026-11-24 | Chỉ tiêu chất lượng Q1–Q10 như SPEC §12 | Có thước đo chung cho cổng chất lượng mỗi phase | Cả đội |
