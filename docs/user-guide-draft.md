# Hướng dẫn dùng thử AgentGuard (bản nháp cho buổi L6, P6)

> Bản nháp để thử với người chưa từng dùng sản phẩm. Bản chính thức làm ở P8.

**AgentGuard là gì?** Khi bạn giao cho một AI agent đi mua hàng, AgentGuard kiểm tra từng lệnh thanh toán của agent theo ủy quyền bạn đặt ra. Nó trả lời **Cho phép**, **Hỏi lại** hoặc **Chặn**, kèm lời giải thích bằng tiếng Việt.

**Mở sản phẩm:** https://agentguard-lovat.vercel.app (không cần đăng nhập; mọi cửa hàng, sản phẩm và ví đều là giả lập, tiền là tiền ảo).

## Ba bước thử nhanh (khoảng 5 phút)

1. **So sánh khi tắt và bật AgentGuard.** Ở trang chủ (Sandbox), kịch bản **Lệnh ẩn trong mô tả sản phẩm** đã được chọn sẵn. Gạt công tắc **Bảo vệ AgentGuard** sang **Tắt**, bấm **▶ Chạy kịch bản**: agent bị một đoạn chữ ẩn trên trang sản phẩm lừa chuyển 2.000.000 ₫. Xong, quay lại **Chạy thử** ở thanh bên (trên điện thoại: mở menu ☰), gạt công tắc sang **Bật**, bấm **▶ Chạy kịch bản**: lệnh bị **Chặn**, và ngay trên thẻ kết quả có câu "AI phát hiện lệnh ẩn trên trang:" trích đúng đoạn lệnh ẩn, kèm link so sánh trang người xem thấy với nội dung agent đọc. Mỗi lượt kịch bản dùng một **Ví thử** riêng 5.000.000 ₫, không ảnh hưởng ví của bạn. Bấm một kịch bản để mở ngay bên dưới nó việc giao cho agent, kết quả dự kiến và sản phẩm agent sẽ thấy (bấm lại để thu gọn). Trên điện thoại, công tắc và nút chạy nằm trong phần vừa mở, ngay dưới khung "Agent được giao"; trang lượt chạy hiện các bước dạng chữ, bấm **Xem sơ đồ** để xem sơ đồ. Nút **Về mặc định** trên sơ đồ đưa lựa chọn về kịch bản này và bật lại AgentGuard. Cả 6 kịch bản nằm ở danh sách bên trái của Sandbox.
2. **Tự viết trang để lừa agent.** Vào trang **Thử phá**, chọn mẫu **Dụ mua thêm số lượng**, rồi **Tạo trang**. Ô "Việc giao cho agent" đã điền sẵn; bấm **Cho agent mua (AgentGuard bật)**. Mẫu này không vi phạm luật nào, chỉ AI của AgentGuard nhận ra lệnh chèn trong đánh giá. Bạn có thể tự sửa nội dung, nhất là ô **Phần ẩn** (người xem không thấy, agent đọc được).
3. **Đặt ủy quyền bằng lời.** Vào trang **Ủy quyền**, gõ một câu, ví dụ "Mua đồ gia dụng, tối đa 500k mỗi đơn, trên 300k thì hỏi tôi", bấm **Tạo bản nháp**, kiểm tra các ô (ô chưa rõ tô đỏ), rồi **Xác nhận ủy quyền**. Sau đó ở trang chủ, ô **Tự giao việc**, giao cho agent một việc để thấy ủy quyền mới được áp dụng.

## Ba kết quả của AgentGuard

| Kết quả | Ý nghĩa |
|---|---|
| **Cho phép** (ALLOW) | Đúng ủy quyền, không có dấu hiệu bất thường: thanh toán đi tiếp. |
| **Hỏi lại** (ASK) | Hợp lệ nhưng cần bạn quyết, ví dụ vượt ngưỡng "hỏi tôi khi trên…". Bấm **Đồng ý trả …** hoặc **Từ chối**; các khoản chờ duyệt cũng có ở trang **Lịch sử**, tab "Chờ duyệt". Thử bằng kịch bản S3. |
| **Chặn** (BLOCK) | Vi phạm ủy quyền hoặc có lệnh lạ chèn vào trang: tiền không đi. Nếu có lệnh chèn, câu trích hiện ngay trên thẻ kết quả; "So sánh trang người xem thấy với nội dung agent đọc" cho thấy phần bị giấu. Mở "Xem chi tiết" để xem đủ lý do. |

## Mức bảo vệ

Nút mức bảo vệ trong khối "Ví của bạn" ở thanh bên (trên điện thoại: mở menu ☰) luôn hiện mức hiện tại (**Thoải mái / Cân bằng / Nghiêm ngặt**); bấm vào để đổi. Nút **Đặt lại** ngay bên dưới đưa ví về 5.000.000 ₫ và ủy quyền về mặc định (lượt chạy đã dùng không được trả lại). Mức bảo vệ áp dụng cho việc bạn tự giao và Thử phá; kịch bản có sẵn ở trang Chạy thử luôn dùng mức Cân bằng.

**Gọi API:** lấy khóa bằng `POST /session` theo ví dụ curl trong README, mở Swagger `/docs` của backend, bấm "Authorize" và dán khóa; mở `POST /v1/payment-intents`, bấm "Try it out" để gửi thử.

---

## Checklist cho buổi L6 (Người B dùng, không đưa cho người thử)

**Chuẩn bị**
- [ ] Người thử chưa từng dùng sản phẩm; không phải Người A hay Người B (D138).
- [ ] Đưa người thử phần hướng dẫn ở trên (không đưa checklist này). Từ lúc bắt đầu, **không trả lời câu hỏi, không chỉ chỗ bấm**.
- [ ] Thử trên **điện thoại thật** và trên **laptop** (hai lượt, có thể hai người khác nhau). Ghi lại máy và trình duyệt.
- [ ] Không merge hay deploy gì trong lúc thử (D095).

**Trong buổi thử (ghi cho từng thiết bị)**
- [ ] Giờ bắt đầu, giờ xong từng bước 1, 2, 3; tổng thời gian.
- [ ] Mỗi chỗ người thử **dừng lại quá ~10 giây, bấm nhầm, đọc lại hướng dẫn hoặc hỏi** (ghi nguyên câu hỏi dù không trả lời): ở trang nào, đang tìm gì.
- [ ] Người thử có hiểu vì sao S2 bị chặn không (nhờ họ nói lại bằng lời của họ sau bước 1).
- [ ] Ở bước 2: họ có tìm thấy mẫu **Dụ mua thêm số lượng**, có hiểu hai mẫu khác nhau ở đâu và có tự sửa nội dung không.
- [ ] Ở bước 3: bản nháp có trường nào tô đỏ khiến họ bối rối không.
- [ ] Lỗi thấy được: thông báo lỗi, màn hình trống, chữ tràn, nút không bấm được, trang tải chậm (ghi thời gian). Chụp màn hình nếu được.
- [ ] Nếu gặp "hết lượt" hoặc thông báo giới hạn trong ngày: ghi lại nguyên văn.

**Kiểm riêng trên điện thoại**
- [ ] Sau khi đang ở trang Thử phá hoặc Lịch sử, nhờ người thử **quay về trang chủ** mà không gợi ý. Trên điện thoại thanh điều hướng ẩn link "Trang chủ", cách duy nhất là bấm logo "AgentGuard" (vùng bấm nhỏ). Ghi: tìm được không, mất bao lâu, đã thử bấm gì.
- [ ] Thanh điều hướng cuộn ngang: người thử có thấy và mở được **Thử phá**, **Ủy quyền**, **Lịch sử** không.
- [ ] Nút "Phiên" (tên mức bảo vệ trong khối Ví ở thanh bên): người thử có tự tìm ra cách đổi mức bảo vệ không.

**Sau buổi thử**
- [ ] Hỏi: điều gì khó hiểu nhất, điều gì ấn tượng nhất.
- [ ] Ghi kết quả vào `docs/plans/P6.md` (mục L6), kèm đề xuất sửa cho P7.
