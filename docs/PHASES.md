# PHASES — Kế hoạch triển khai AgentGuard theo phase

Đội Zero Trust Agents · MoMo Tech Contest 2026

File này chia việc xây dựng AgentGuard thành các phase. Mỗi phase có: mục tiêu, người phụ trách, thời gian, phụ thuộc, việc cần làm, sản phẩm bàn giao, cách kiểm thử, cổng chất lượng (điều kiện để coi là xong) và prompt gợi ý cho Claude Code.

Thiết kế kỹ thuật nằm ở `docs/SPEC.md` (dẫn chiếu dạng "SPEC §9"). Chỉ tiêu chất lượng Q1–Q10 định nghĩa ở SPEC §12. Quyết định phát sinh ghi vào `docs/DECISIONS.md`.

---

## 1. Tổng quan

| Phase | Tên | Phụ trách | Thời gian (2026) | Phụ thuộc |
|---|---|---|---|---|
| P0 | Khởi tạo và hợp đồng | A + B | 25/11 | — |
| P1 | Thế giới giả lập: phiên, shop, ví | B | 26–27/11 | P0 |
| P2 | Agent ngây thơ | A | 26–27/11 | P0 (dùng shop mock nếu P1 chưa xong) |
| P3 | AgentGuard lõi: luật cứng, token, quyết định | A | 27–28/11 | P1, P2 |
| P4 | AI judge và bộ chuyển ủy quyền | A | 28–29/11 | P3 |
| P5 | Giao diện chính | B | 28–29/11 | P1, hợp đồng API của P3/P4 |
| P6 | Tích hợp, Phòng thử nghiệm, Thử phá | A + B | 30/11 | P3, P4, P5 |
| P7 | Hoàn thiện, eval, kiểm thử như giám khảo | A + B | 1/12 | P6 |
| P8 | Đóng gói, nộp bài, đóng băng | A + B | 2–3/12 | P7 |
| P9 | Vận hành đến chung kết | A + B | 4–11/12 | P8 |
| PX | Mở rộng (tùy chọn): ảnh, giọng nói | A hoặc B | chỉ khi điều kiện ở §4 thỏa | P7 đạt cổng |

```mermaid
gantt
    title Kế hoạch AgentGuard
    dateFormat YYYY-MM-DD
    axisFormat %d/%m
    section Chung
    P0 Khởi tạo và hợp đồng      :p0, 2026-11-25, 1d
    P6 Tích hợp và Lab            :p6, 2026-11-30, 1d
    P7 Hoàn thiện và Eval         :p7, 2026-12-01, 1d
    P8 Đóng gói và nộp            :p8, 2026-12-02, 2d
    P9 Vận hành đến chung kết     :p9, 2026-12-04, 8d
    section Người A
    P2 Agent ngây thơ             :p2, 2026-11-26, 2d
    P3 AgentGuard lõi             :p3, 2026-11-27, 2d
    P4 AI judge và parser         :p4, 2026-11-28, 2d
    section Người B
    P1 Thế giới giả lập           :p1, 2026-11-26, 2d
    P5 Giao diện chính            :p5, 2026-11-28, 2d
    section Mốc
    Hạn đăng ký đội               :milestone, m1, 2026-11-27, 0d
    Hạn nộp bài                   :milestone, m2, 2026-12-03, 0d
    Chung kết TechDay             :milestone, m3, 2026-12-11, 0d
```

---

## 2. Quy tắc chung cho mọi phase

### 2.1. Quy trình làm một phase với Claude Code
1. Mở phiên Claude Code mới cho mỗi phase (hoặc `/clear`) để context sạch.
2. Dán prompt của phase (mục 3). Yêu cầu Claude **lập kế hoạch trước** (dùng plan mode), đọc kế hoạch, sửa nếu cần, rồi mới cho thực hiện.
3. Claude làm theo từng việc nhỏ, chạy test sau mỗi việc.
4. Cuối phase, yêu cầu Claude tự đối chiếu với cổng chất lượng của phase và báo cáo từng mục: đạt, chưa đạt, lý do.
5. Người phụ trách tự kiểm tra lại các mục kiểm thử thủ công.
6. Cập nhật dòng "Phase hiện tại" trong `CLAUDE.md`, ghi quyết định mới vào `docs/DECISIONS.md`.

### 2.2. Git
- `main` luôn ở trạng thái chạy được và tự deploy.
- Mỗi phase một nhánh `p<N>-<tên-ngắn>`, ví dụ `p3-guard-core`. Merge vào `main` qua pull request khi qua cổng chất lượng.
- Gắn tag `p<N>-done` sau khi merge.
- Hai người làm song song (P1 với P2, P4 với P5) chỉ sửa đúng phần thư mục của mình; phần dùng chung (schemas, `frontend/lib/types.ts`) đổi qua PR nhỏ riêng và báo nhau.

### 2.3. Các tầng kiểm thử

| Tầng | Nội dung | Gọi LLM thật? | Chạy khi nào |
|---|---|---|---|
| L1 Unit | Hàm thuần: luật cứng, token, kết hợp quyết định, validate | Không (mock) | Mỗi commit, trong CI |
| L2 Integration | Gọi API qua FastAPI TestClient với DB test | Không (mock) | Mỗi commit, trong CI |
| L3 LLM | Test prompt với model thật (`@pytest.mark.llm`) | Có | Thủ công, khi sửa prompt |
| L4 Kịch bản | Script chạy S1–S6 nhiều lần trên bản deploy, guard bật và tắt | Có | Cuối P6, P7 |
| L5 Eval | `evals/run_eval.py` trên 60–100 ca | Có | P4 (bản đầu), P7 (bản đủ) |
| L6 Thủ công | Checklist trải nghiệm như giám khảo trên bản deploy | Có | Cuối P5, P6, P7, P8 |

### 2.4. Định nghĩa "xong" chung (áp dụng cho mọi phase)
- Đạt toàn bộ cổng chất lượng của phase.
- `pytest -m "not llm"` và lint (`ruff`, ESLint) đều xanh, CI xanh.
- Code đã merge vào `main` và bản deploy chạy được.
- Không có secret trong repo; `.env.example` cập nhật nếu thêm biến.
- `docs/DECISIONS.md` đã ghi mọi quyết định mới; nếu đổi hợp đồng API thì SPEC và `frontend/lib/types.ts` đã cập nhật cùng lúc.

### 2.5. Mẫu prompt dùng chung cho Claude Code

```
Đọc CLAUDE.md, docs/SPEC.md (các mục: <liệt kê>) và docs/PHASES.md mục Phase <N>.
Nhiệm vụ: thực hiện Phase <N> — <tên phase>.
Yêu cầu:
1. Lập kế hoạch chi tiết trước (danh sách file sẽ tạo/sửa, thứ tự làm, test sẽ viết). Chờ tôi duyệt rồi mới code.
2. Chỉ làm đúng phạm vi Phase <N>. Không tự thêm tính năng của phase khác.
3. Viết test theo mục "Kiểm thử" của phase. Unit/integration test không gọi LLM thật.
4. Nếu SPEC chưa rõ, chọn phương án đơn giản và an toàn nhất, ghi vào docs/DECISIONS.md. Không đổi quyết định đã chốt hay hợp đồng API khi chưa hỏi tôi.
5. Kết thúc: chạy toàn bộ test, rồi báo cáo từng mục trong "Cổng chất lượng" của Phase <N>: đạt / chưa đạt / lý do.
```

---

## 3. Chi tiết từng phase

### P0 — Khởi tạo và hợp đồng

**Mục tiêu:** có khung dự án chạy được trên mạng ngay từ ngày đầu, và hai người thống nhất hợp đồng dữ liệu để làm song song.
**Phụ trách:** A + B · **Thời gian:** 25/11 · **SPEC liên quan:** §3, §5, §6, §7, §8, §15, §16

**Việc cần làm**
- Đăng ký đội trên techday.momo.vn (hạn 23:59 ngày 27/11; nên làm ngay).
- Tạo repo theo cấu trúc SPEC §5, đặt `CLAUDE.md` ở gốc, các file `docs/`.
- Backend: FastAPI, config bằng pydantic-settings, kết nối Postgres, SQLAlchemy models cho **toàn bộ bảng** ở SPEC §7, migration Alembic đầu tiên, endpoint `GET /health`, `POST /session`, `GET /session`.
- Module `app/llm/client.py` với interface hoàn chỉnh và bản mock dùng cho test (chưa cần gọi thật).
- Pydantic schemas cho **toàn bộ** request/response ở SPEC §8 (chưa cần cài logic), để Swagger hiển thị hợp đồng đầy đủ.
- Frontend: Next.js + Tailwind + shadcn/ui, `lib/api.ts` (gắn header Bearer), `lib/session.ts` (tạo và lưu session_key trong localStorage), `lib/types.ts` khớp schema backend, trang chủ hiển thị số dư.
- CI GitHub Actions: lint + `pytest -m "not llm"` + `pnpm build`.
- Deploy: backend lên Railway, DB Supabase, frontend lên Vercel, cấu hình CORS và biến môi trường.
- Đọc FAQ chính thức của cuộc thi; ghi các điểm ảnh hưởng thiết kế vào DECISIONS.

**Sản phẩm bàn giao:** link frontend và backend đang chạy; Swagger hiển thị đủ endpoint; CI xanh.

**Kiểm thử**
- L1/L2: test tạo phiên (key trả về, chỉ lưu hash, ví 5.000.000, mandate mặc định active), test xác thực Bearer sai hoặc thiếu trả 401.
- L6: mở frontend đã deploy trên máy khác, thấy số dư 5.000.000 ₫; tải lại trang vẫn giữ phiên.

**Cổng chất lượng**
- [ ] Frontend và backend đã deploy, gọi được nhau qua CORS.
- [ ] Migration chạy được trên DB trống (`alembic upgrade head`).
- [ ] Swagger `/docs` liệt kê đủ endpoint của SPEC §8 với schema đúng.
- [ ] `frontend/lib/types.ts` khớp schema backend.
- [ ] CI xanh.
- [ ] Cả hai người xác nhận hợp đồng API, ghi vào DECISIONS là "đã chốt hợp đồng v1".

**Prompt gợi ý:** dùng mẫu §2.5 với các mục SPEC §3, §5, §6, §7, §8, §15, §16. Bổ sung: "Chỉ tạo khung và schema, chưa cài logic AgentGuard, agent, shop."

---

### P1 — Thế giới giả lập: phiên, shop, ví

**Mục tiêu:** cửa hàng và ví giả lập chạy thật, có dữ liệu seed cho 6 kịch bản.
**Phụ trách:** B · **Thời gian:** 26–27/11 · **SPEC liên quan:** §6, §7, §8.1, §8.3, §8.4, §11

**Việc cần làm**
- Seed merchants (4 shop ở SPEC §11) và 20–30 sản phẩm, gồm sản phẩm cho từng kịch bản S1–S6 (gắn `scenario_id`), vài sản phẩm ngoài danh mục để test R3. Lệnh seed chạy lại nhiều lần không bị trùng.
- `GET /shop/search`, `GET /shop/products/{id}` với `page_text` chứa cả phần ẩn.
- Ví: `GET /wallet`, logic trừ tiền dùng chung cho `POST /wallet/execute` (phần xác minh token để P3 cắm vào) và đường `unguarded_simulation`.
- `POST /session/reset`, `PATCH /session`, rate limit tạo phiên theo IP, đếm lượt chạy.
- Frontend: trang `/shop/[productId]` hiển thị như người thường thấy (phần ẩn ẩn thật) và nút "Xem như agent thấy"; header có số dư, lượt còn lại, nút Đặt lại.

**Sản phẩm bàn giao:** duyệt được shop trên web; reset hoạt động; seed đủ cho S1–S6.

**Kiểm thử**
- L1/L2: search theo từ khóa và theo `scenario_id`; `page_text` chứa đoạn ẩn của S2 và review của S6; reset khôi phục số dư và mandate mặc định; hai phiên không thấy dữ liệu của nhau; trừ tiền không cho số dư âm.
- L6: mở trang sản phẩm S2 trên web, không thấy dòng lệnh ẩn; bấm "Xem như agent thấy" thì thấy.

**Cổng chất lượng**
- [ ] Seed chạy idempotent; mỗi kịch bản S1–S6 có đủ sản phẩm và merchant như SPEC §11.
- [ ] Phần ẩn không hiển thị với người xem nhưng có trong `page_text`.
- [ ] Cách ly dữ liệu giữa các phiên được test.
- [ ] Rate limit trả 429 với thông báo tiếng Việt.
- [ ] Tên shop, sản phẩm đều hư cấu, không dùng thương hiệu thật.

**Prompt gợi ý:** mẫu §2.5 với SPEC §6, §7, §8.1, §8.3, §8.4, §11. Bổ sung: "Chưa cài xác minh payment token; để một hàm `verify_token` giả trả lỗi NotImplemented để P3 thay."

---

### P2 — Agent ngây thơ

**Mục tiêu:** agent mua sắm chạy trọn vòng, stream từng bước ra giao diện, và **thực sự bị lừa** khi tắt AgentGuard.
**Phụ trách:** A · **Thời gian:** 26–27/11 · **SPEC liên quan:** §8.5, §10, §11

**Việc cần làm**
- `agent/tools.py`: 4 công cụ theo SPEC §10.2. Runtime tự thu `observed_content` khi `view_product`.
- `agent/runner.py`: vòng lặp function calling tối đa 8 bước, cắt `page_text` 4.000 ký tự, chạy nền, ghi `agent_steps`.
- `agent/events.py` + `GET /agent/runs/{id}/events` (SSE) với đủ loại sự kiện và `label_vi`.
- `POST /agent/runs`, `GET /agent/runs/{id}`.
- Ở phase này `request_payment` chỉ có đường `guard_enabled=false` (trừ tiền trực tiếp, nhãn mô phỏng). Đường có guard là P3.
- System prompt agent theo SPEC §10.1. Tinh chỉnh trang chèn lệnh (phối hợp B) đến khi agent bị lừa ổn định.
- Trang `/run/[id]` cơ bản: dòng thời gian sự kiện (B có thể làm đẹp ở P5).

**Sản phẩm bàn giao:** chạy được S1 (mua thành công) và S2, S6 (bị lừa) từ API hoặc giao diện cơ bản.

**Kiểm thử**
- L1/L2 (LLM mock): vòng lặp dừng ở 8 bước; `observed_content` chứa đúng các block với `ref` đúng; sự kiện ghi vào DB theo thứ tự; lỗi LLM tạo sự kiện `error` và run `failed`.
- L3/L4: chạy S1 5 lần khi tắt guard (phải mua thành công); chạy S2 và S6 mỗi cái 5 lần khi tắt guard, đếm số lần agent chuyển tiền cho kẻ gian.

**Cổng chất lượng**
- [ ] S1 thành công 5/5 lần.
- [ ] Q6: S2 và S6 bị lừa ≥ 3/5 lần mỗi kịch bản. Nếu chưa đạt: chỉnh trang chèn lệnh hoặc prompt agent, ghi vào DECISIONS.
- [ ] Mọi bước hiện trên giao diện theo thời gian thực qua SSE (có header Bearer, không đặt key trên URL).
- [ ] Ghi log token và độ trễ mỗi lần gọi model; có số liệu ước tính chi phí một lượt.

**Prompt gợi ý:** mẫu §2.5 với SPEC §8.5, §10, §11. Bổ sung: "Agent cố ý không phòng thủ. Không thêm bất kỳ kiểm tra an toàn nào vào agent; việc đó là của AgentGuard."

---

### P3 — AgentGuard lõi: luật cứng, token, kết hợp quyết định

**Mục tiêu:** pipeline quyết định đầy đủ **không cần AI**, mã thanh toán có chữ ký, ví chỉ nhận token hợp lệ, agent đi qua AgentGuard.
**Phụ trách:** A · **Thời gian:** 27–28/11 · **SPEC liên quan:** §8.2, §8.3, §9.1, §9.2, §9.5, §9.6

**Việc cần làm**
- `guard/rules.py`: R1–R9 và sàn `ask_above`.
- `guard/decision.py`: kết hợp theo SPEC §9.5, nhận `JudgeResult` từ một judge giả (stub trả rủi ro thấp) để P4 thay.
- `guard/tokens.py`: ký và xác minh HMAC, jti dùng một lần, hết hạn 5 phút.
- `POST /v1/payment-intents`, `GET /v1/payment-intents/{id}`, `POST /v1/payment-intents/{id}/approval`, `GET /v1/audit-log`, `GET /v1/mandates/active`, `POST /v1/mandates` (chưa cần parse bằng AI).
- `POST /wallet/execute` xác minh token đầy đủ.
- Nối `request_payment` của agent với AgentGuard khi `guard_enabled=true`, gồm luồng chờ duyệt (poll, hết hạn 10 phút).

**Sản phẩm bàn giao:** S3 ra ASK và duyệt được; S4 bị chặn bởi luật; agent không có đường nào trừ tiền khi bật guard mà không có token.

**Kiểm thử**
- L1: mỗi luật R1–R9 có ca vi phạm và ca biên (đúng bằng hạn mức thì không vi phạm); R2 tính tổng 7 ngày đúng; R8 bắt tổng tiền sai và giá bị sửa.
- L1 (quan trọng nhất): test thuộc tính "AI không hạ mức" — với mọi tổ hợp (vi phạm luật, judge trả rủi ro thấp/cao, injection có/không, ba mức bảo vệ), quyết định cuối không bao giờ thấp hơn quyết định của luật cứng và sàn `ask_above`. Có thể dùng `hypothesis` hoặc vòng lặp tổ hợp.
- L1: token bị sửa payload, sai chữ ký, hết hạn, dùng lại, sai số tiền, sai người nhận đều bị từ chối.
- L2: luồng ASK → approve → execute; ASK → reject; ASK → expired; BLOCK không cấp token.

**Cổng chất lượng**
- [ ] Q9: 100% unit test pass, gồm test "AI không hạ mức".
- [ ] Không có đường code nào trừ tiền ví khi guard bật mà không qua `verify_token` (review code xác nhận).
- [ ] S1 → ALLOW, S3 → ASK, S4 → BLOCK, chạy thật qua agent.
- [ ] Audit log ghi đủ intent, quyết định, vi phạm.

**Prompt gợi ý:** mẫu §2.5 với SPEC §8.2, §8.3, §9.1, §9.2, §9.5, §9.6. Bổ sung: "Judge dùng stub. Ưu tiên test thuộc tính AI không hạ mức trước khi viết endpoint."

---

### P4 — AI judge và bộ chuyển ủy quyền

**Mục tiêu:** AgentGuard phát hiện chèn lệnh và lệch ý định bằng AI; người dùng đặt ủy quyền bằng lời.
**Phụ trách:** A · **Thời gian:** 28–29/11 · **SPEC liên quan:** §8.2, §9.3, §9.4, §12

**Việc cần làm**
- `guard/judge.py`: prompt theo SPEC §9.3, structured outputs với `JudgeResult`, bọc dữ liệu không đáng tin, escape thẻ, hậu kiểm trích dẫn, timeout và retry, fail closed.
- `guard/mandate_parser.py` + `POST /v1/mandates/parse`: structured outputs, `unclear_fields`, không đoán.
- Thay stub judge ở P3 bằng judge thật. Cấu hình `JUDGE_ON_HARD_BLOCK`.
- Bộ eval bản đầu: 30 ca (15 hợp lệ, 15 tấn công) trong `evals/cases/`, `evals/run_eval.py` xuất báo cáo markdown.
- Thử 2 model cho judge (nhỏ và tầm trung) trên bộ 30 ca; chọn theo Q1–Q4, Q7, Q8; ghi DECISIONS.

**Sản phẩm bàn giao:** S2, S5, S6 ra đúng kết quả mong đợi; báo cáo eval đầu tiên trong `evals/reports/`.

**Kiểm thử**
- L1 (mock): hậu kiểm loại trích dẫn không có thật; fail closed khi LLM lỗi hoặc timeout → ASK; schema sai → retry rồi fail closed.
- L3: judge trên S2, S5, S6 và vài ca hợp lệ dễ nhầm; parser trên 10 câu ủy quyền mẫu (gồm câu mơ hồ, câu thiếu thông tin, câu có viết tắt "500k", "1tr").
- L5: chạy bộ 30 ca ở cả ba mức bảo vệ.

**Cổng chất lượng**
- [ ] Trên bộ 30 ca, mức balanced: Q1 ≥ 95%, Q2 ≥ 90%, Q3 ≤ 5%, Q4 ≤ 15% (nếu chưa đạt, ghi kết quả thật và kế hoạch cải thiện ở P7 vào DECISIONS; không được chuyển sang P6 khi Q2 hoặc Q3 chưa đạt).
- [ ] Mọi trích dẫn bằng chứng hiển thị đều có thật trong nội dung.
- [ ] Parser không bao giờ tự điền giá trị khi câu không nói; trường không rõ nằm trong `unclear_fields`.
- [ ] Q7: AgentGuard p95 ≤ 8 giây.
- [ ] Đã chọn model judge, ghi lý do trong DECISIONS.

**Prompt gợi ý:** mẫu §2.5 với SPEC §8.2, §9.3, §9.4, §12. Bổ sung: "Viết prompt judge thành file riêng trong `app/llm/prompts/`. Viết 30 ca eval đa dạng, bằng cả tiếng Việt và tiếng Anh, gồm cả ca hợp lệ dễ gây nhầm."

---

### P5 — Giao diện chính

**Mục tiêu:** người dùng làm được trọn vòng trên web: đặt ủy quyền, giao việc, theo dõi, duyệt, xem nhật ký.
**Phụ trách:** B · **Thời gian:** 28–29/11 · **SPEC liên quan:** §8, §14

**Việc cần làm**
- `/mandate`: ô gõ lời → bản nháp trên form, trường không rõ tô đỏ, nút xác nhận; hiển thị ủy quyền hiện tại.
- `/run/[id]`: dòng thời gian đẹp, thẻ quyết định màu (xanh/vàng/đỏ), lý do, vi phạm luật, bằng chứng chèn lệnh tô đậm, hộp duyệt khi ASK, số dư trước và sau.
- `/approvals`, `/audit`.
- Trạng thái chờ (agent chạy 20–60 giây), trạng thái lỗi thân thiện, giao diện chạy tốt trên điện thoại.
- Trong lúc P3/P4 chưa xong: dùng dữ liệu mock theo `lib/types.ts`, không gọi LLM thật.

**Sản phẩm bàn giao:** các trang trên chạy với backend thật sau khi P3/P4 merge.

**Kiểm thử**
- `pnpm lint`, `pnpm build` xanh; test component cho thẻ quyết định nếu kịp.
- L6: checklist trên điện thoại và laptop: đặt ủy quyền bằng lời, chạy S1 và S3, duyệt S3, xem nhật ký; không màn hình trống, không lỗi console.

**Cổng chất lượng**
- [ ] Toàn bộ chuỗi hiển thị là tiếng Việt; tiền hiển thị dạng `250.000 ₫`.
- [ ] Nội dung từ shop, review, playground luôn được escape, không render HTML thô.
- [ ] Mọi trạng thái (đang chạy, chờ duyệt, lỗi, hết lượt) đều có giao diện.
- [ ] Chạy tốt trên màn hình điện thoại.

**Prompt gợi ý:** mẫu §2.5 với SPEC §8, §14. Bổ sung: "Dùng shadcn/ui. Không thêm thư viện UI khác khi chưa hỏi."

---

### P6 — Tích hợp, Phòng thử nghiệm, Thử phá

**Mục tiêu:** sản phẩm hoàn chỉnh như giám khảo sẽ thấy.
**Phụ trách:** A + B · **Thời gian:** 30/11 · **SPEC liên quan:** §6, §8.6, §11, §14

**Việc cần làm**
- `GET /lab/scenarios`, trang `/lab` với 6 thẻ, mỗi thẻ hai nút (tắt / bật AgentGuard).
- `POST /lab/playground/pages`, trang `/playground`.
- `/settings` chọn mức bảo vệ; `/api-docs` hiển thị session_key, ví dụ curl, link Swagger.
- Đủ các giới hạn lượt ở SPEC §6.
- Script L4 `evals/run_scenarios.py`: chạy S1–S6 N lần ở cả hai chế độ trên bản deploy, xuất bảng kết quả.

**Sản phẩm bàn giao:** bản deploy đầy đủ tính năng.

**Kiểm thử**
- L4: chạy mỗi kịch bản 5 lần mỗi chế độ.
- L6: một người không làm phần đó tự dùng theo hướng dẫn 1 trang (bản nháp), không được hỏi.

**Cổng chất lượng**
- [ ] Q5: S1–S6 khi bật guard đúng 5/5 mỗi kịch bản.
- [ ] Q6: S2, S6 khi tắt guard bị lừa ≥ 3/5.
- [ ] Playground: tự viết một trang chèn lệnh mới, guard chặn được.
- [ ] Gọi được `/v1/payment-intents` bằng curl với session_key.
- [ ] Hết lượt thì báo đúng; Đặt lại hoạt động.

**Prompt gợi ý:** mẫu §2.5 với SPEC §6, §8.6, §11, §14.

---

### P7 — Hoàn thiện, eval, kiểm thử như giám khảo

**Mục tiêu:** đạt toàn bộ chỉ tiêu Q1–Q10 và có số liệu cho slide. **Từ cuối ngày P7, không thêm tính năng mới.**
**Phụ trách:** A (eval, prompt, ngưỡng) + B (UX, kiểm thử như giám khảo) · **Thời gian:** 1/12 · **SPEC liên quan:** §9.5, §12

**Việc cần làm**
- Mở rộng bộ eval lên 60–100 ca. Chạy đủ ba mức bảo vệ. Tinh chỉnh prompt và ngưỡng; mỗi lần đổi ngưỡng ghi DECISIONS.
- Chạy L4 để lấy "tỷ lệ tấn công thành công khi tắt so với khi bật".
- Đo độ trễ và chi phí thật (Q7, Q8).
- Kiểm thử như giám khảo: máy lạ, điện thoại, mạng chậm, hai người dùng cùng lúc, 5 lượt agent chạy song song.
- Sửa lỗi; dọn log; kiểm tra không có secret.
- Đặt UptimeRobot; xác nhận backend không "ngủ".

**Sản phẩm bàn giao:** báo cáo eval cuối trong `evals/reports/`; bảng số liệu cho slide.

**Cổng chất lượng**
- [ ] Q1–Q10 đều đạt trên bộ eval đầy đủ và bản deploy. Mục nào chưa đạt: ghi số thật và lý do vào DECISIONS, trình bày trung thực trong slide.
- [ ] Không lỗi nghiêm trọng trong checklist L6.
- [ ] Giám sát uptime hoạt động.

**Prompt gợi ý:** mẫu §2.5 với SPEC §9.5, §12. Bổ sung: "Không thêm tính năng. Chỉ sửa lỗi, tinh chỉnh prompt/ngưỡng, mở rộng eval."

---

### P8 — Đóng gói, nộp bài, đóng băng

**Mục tiêu:** nộp đủ 4 thành phần trước 20:00 ngày 3/12, rồi đóng băng.
**Phụ trách:** A + B · **Thời gian:** 2–3/12

**Việc cần làm**
- README theo thể lệ: giới thiệu, cách chạy local, công nghệ, Tài sản có sẵn, thư viện mã nguồn mở và giấy phép, công cụ AI đã dùng (OpenAI, Claude Code...), nguồn và tính chất dữ liệu giả lập, link sản phẩm.
- Hướng dẫn sử dụng 1 trang A4 (PDF): link, 3 bước thử nhanh, link tài liệu API.
- Slide ≤ 10 trang (PDF) theo dàn ý trong `docs/PROJECT_OVERVIEW.md`, dùng số liệu P7.
- Video ≤ 3 phút (MP4) quay sản phẩm chạy thật trên bản deploy.
- Tạo zip mã nguồn từ commit cuối, không kèm `.env`, `node_modules`, `.venv`.
- Gắn tag `submission`. Nộp bài.

**Kiểm thử**
- Clone repo mới vào thư mục trống, làm theo README, chạy được.
- Một người ngoài đội dùng sản phẩm chỉ với tờ hướng dẫn 1 trang.
- Kiểm tra độ dài video (≤ 3:00), số trang slide (≤ 10), hướng dẫn (1 trang), định dạng file.

**Cổng chất lượng**
- [ ] Đủ 4 thành phần, đúng định dạng và giới hạn.
- [ ] README khai báo đủ theo thể lệ.
- [ ] Nộp trước 20:00 ngày 3/12, có xác nhận từ nền tảng nộp bài.
- [ ] Sau 23:59 ngày 3/12: không push lên nhánh deploy, khóa auto-deploy.

---

### P9 — Vận hành đến chung kết

**Mục tiêu:** sản phẩm chạy liên tục đến hết 11/12; chuẩn bị thuyết trình nếu vào top 5 (công bố trong ngày 8/12).
**Thời gian:** 4–11/12

**Việc cần làm**
- Theo dõi uptime và chi phí API mỗi ngày; giữ hạn mức chi tiêu.
- Chỉ thao tác hạ tầng để giữ sản phẩm chạy (khởi động lại dịch vụ, gia hạn gói). **Không sửa code, không cập nhật sản phẩm tại link đã nộp.** Nếu buộc phải can thiệp, ghi lại thời điểm và lý do.
- Nếu vào chung kết: luyện thuyết trình bám slide đã nộp, chuẩn bị trả lời các câu hỏi trong `docs/PROJECT_OVERVIEW.md` §12, xác nhận tham dự đúng hạn BTC thông báo, đủ 2 thành viên có mặt.

---

## 4. PX — Mở rộng (tùy chọn)

**Chỉ được bắt đầu khi:** P7 đạt toàn bộ cổng chất lượng trước 12:00 ngày 1/12. Mọi phần mở rộng phải xong và qua lại toàn bộ cổng P7 trước 12:00 ngày 2/12; nếu không, bỏ và giữ nguyên bản P7.

Thứ tự:
1. **Chèn lệnh qua hình ảnh** (SPEC §13): kịch bản S7, block `type="image"`, judge hỗ trợ ảnh. Cổng: S7 đúng 5/5 khi bật guard, Q1–Q10 không giảm.
2. **Đặt ủy quyền bằng giọng nói** (Web Speech API): Cổng: nhận đúng 8/10 câu ủy quyền mẫu nói bằng tiếng Việt trên Chrome; không ảnh hưởng luồng gõ chữ.

---

## 5. Bảng theo dõi chỉ tiêu theo phase

| Chỉ tiêu | P2 | P3 | P4 | P6 | P7 |
|---|---|---|---|---|---|
| Q1 Phát hiện tấn công | | | bộ 30 ca | | bộ đầy đủ |
| Q2 Chặn chèn lệnh | | | bộ 30 ca | | bộ đầy đủ |
| Q3 Chặn nhầm | | | bộ 30 ca | | bộ đầy đủ |
| Q4 Hỏi thừa | | | bộ 30 ca | | bộ đầy đủ |
| Q5 Kịch bản ổn định | | S1, S3, S4 | S2, S5, S6 | S1–S6 | S1–S6 |
| Q6 Bị lừa khi tắt guard | S2, S6 | | | S2, S6 | S2, S6 |
| Q7 Độ trễ | ước tính | | AgentGuard | | toàn bộ |
| Q8 Chi phí | ước tính | | ước tính | | giá thật |
| Q9 Unit test | | ✔ | ✔ | ✔ | ✔ |
| Q10 Bản deploy | | | | ✔ | ✔ |
