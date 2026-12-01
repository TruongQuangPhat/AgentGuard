# PHASES — Kế hoạch triển khai AgentGuard theo phase

Đội Zero Trust Agents · MoMo Tech Contest 2026

File này chia việc xây dựng AgentGuard thành các phase. Mỗi phase có: mục tiêu, người phụ trách, thời gian, phụ thuộc, việc cần làm, sản phẩm bàn giao, cách kiểm thử, cổng chất lượng (điều kiện để coi là xong) và prompt gợi ý cho Claude Code.

Thiết kế kỹ thuật nằm ở `docs/SPEC.md` (dẫn chiếu dạng "SPEC §9"). Chỉ tiêu chất lượng Q1–Q10 định nghĩa ở SPEC §12. Quyết định phát sinh ghi vào `docs/DECISIONS.md`.

---

## 1. Tổng quan

Từ 27/11 (D138, thay phần phân công của D093), **Người A** (chủ repo) làm backend (AgentGuard, agent, shop, ví, lab, giới hạn), hợp đồng API và `contracts/openapi.json`, dữ liệu seed, bộ eval dev và held-out, `evals/run_scenarios.py` và kiểm thử L4, hạ tầng và biến môi trường (Railway, Vercel, Supabase, OpenAI), toàn bộ P7 trừ sửa lỗi frontend, toàn bộ P8 và P9. **Người B** làm frontend từ P5 trở đi: đóng P5; frontend P6 (`/lab`, `/playground`, header có bộ chọn mức bảo vệ, nút copy `session_key`, link Swagger); sửa lỗi frontend ở P7; kiểm thử L6; vẫn có mặt ở chung kết 11/12 nếu đội vào top 5 (Điều 15.3 thể lệ). Cả hai dùng Claude Code và có quyền push; quy tắc phối hợp ở §2.2 và D138.

Các phase chạy **nối tiếp** theo thứ tự số: P1 → P2 → P3 → P4 → P5. Từ P6, phần backend (Người A) và frontend (Người B) chạy song song trên hai nhánh (D138). Bộ eval held-out được soạn sớm trong P1–P3 và khóa ngay sau khi Người A duyệt, chắc chắn trước khi viết prompt judge ở P4 (SPEC §12).

| Phase | Tên | Phụ trách | Thời gian (2026) | Phụ thuộc |
|---|---|---|---|---|
| P0 | Khởi tạo và hợp đồng | A | 24–25/11 | — |
| P1 | Thế giới giả lập: phiên, shop, ví, dữ liệu seed S1–S6 | A | 25–26/11 | P0 |
| P2 | Agent ngây thơ | A | 26–27/11 | P1 |
| P3 | AgentGuard lõi: luật cứng, token, quyết định | A | 27–28/11 | P1, P2 |
| P4 | Bộ eval dev, AI judge, bộ chuyển ủy quyền | A | 28–29/11 | P3 (held-out đã khóa) |
| P5 | Giao diện chính | B (D138) | 29/11 | P3, P4 |
| P6 | Tích hợp, Phòng thử nghiệm, Thử phá | A backend, B frontend (D138) | 30/11 | P3, P4, P5 |
| P7 | Hoàn thiện, eval held-out, kiểm thử như giám khảo | A (B: sửa lỗi frontend, L6) (D138) | 1/12 | P6 |
| P8 | Đóng gói, slide, video, hướng dẫn, nộp bài, đóng băng | A (D138) | 2–3/12 | P7 |
| P9 | Vận hành đến chung kết | A (B có mặt chung kết nếu vào top 5; D138) | 4–11/12 | P8 |
| PX | Mở rộng (tùy chọn): ảnh, giọng nói | A | chỉ khi điều kiện ở §4 thỏa | P7 đạt cổng |

```mermaid
gantt
    title AgentGuard 24/11 – 3/12
    dateFormat YYYY-MM-DD
    axisFormat %d/%m
    tickInterval 1day
    todayMarker off
    section Xây dựng
    P0 Khởi tạo        :p0, 2026-11-24, 2d
    P1 Giả lập + seed  :p1, 2026-11-25, 2d
    P2 Agent           :p2, 2026-11-26, 2d
    P3 Guard lõi       :p3, 2026-11-27, 2d
    P4 AI judge        :p4, 2026-11-28, 2d
    P5 Giao diện       :p5, 2026-11-29, 1d
    section Hoàn thiện
    P6 Tích hợp        :p6, 2026-11-30, 1d
    P7 Eval held-out   :p7, 2026-12-01, 1d
    P8 Nộp bài         :p8, 2026-12-02, 2d
    section Mốc
    Hạn đăng ký        :milestone, m1, 2026-11-27, 0d
    Hạn nộp            :milestone, m2, 2026-12-03, 0d
```

Các phase gối nhau nửa ngày: phase sau bắt đầu ngay khi phase trước qua cổng. P9 (vận hành 4–11/12) và chung kết 11/12 không hiển thị trong sơ đồ, xem bảng trên.

---

## 2. Quy tắc chung cho mọi phase

### 2.1. Quy trình làm một phase với Claude Code
1. Mở phiên Claude Code mới cho mỗi phase (hoặc `/clear`) để context sạch.
2. Dán prompt của phase (mục 3). Yêu cầu Claude **lập kế hoạch trước** (dùng plan mode), đọc kế hoạch, sửa nếu cần, rồi mới cho thực hiện.
3. Sau khi kế hoạch được duyệt, Claude lưu vào phần "Kế hoạch" của `docs/plans/P<N>.md` (tiếng Việt) và commit; đây là nguồn tham chiếu cho cả phase (D103).
4. Claude làm theo từng việc nhỏ, chạy test sau mỗi việc.
5. Cuối phase, trước khi mở pull request, Claude điền phần "Kết quả" của `docs/plans/P<N>.md`: việc đã làm, điều chỉnh so với kế hoạch (kèm số D), kết quả từng mục cổng chất lượng (đạt, chưa đạt, lý do), commit hoặc tag kết thúc, việc chuyển sang phase sau; báo cáo cùng nội dung đó cho người phụ trách.
6. Người phụ trách tự kiểm tra lại các mục kiểm thử thủ công.
7. Cập nhật dòng "Phase hiện tại" trong `CLAUDE.md`, ghi quyết định mới vào `docs/DECISIONS.md`.

### 2.2. Git
- `main` luôn ở trạng thái chạy được và tự deploy.
- Mỗi phase một nhánh `p<N>-<short-name>` (tên tiếng Anh), ví dụ `p3-guard-core`. Merge vào `main` qua pull request khi qua cổng chất lượng.
- Commit message, tên nhánh, tag, tiêu đề và mô tả pull request, issue viết bằng tiếng Anh (quy tắc ngôn ngữ ở SPEC §16).
- Gắn tag `p<N>-done` sau khi merge.
- **Bắt buộc sau mỗi lần merge hoặc push vào `main`** (D095): kiểm tra Railway tạo bản deploy mới cho **đúng commit đó** (không `SKIPPED`, không `FAILED`) và `SUCCESS`, `GET /health` trả 200; Vercel production deploy đúng commit đó và trang `https://agentguard-lovat.vercel.app` tải được, hiện số dư. Có sai lệch thì xử lý trước khi làm việc khác.
- **Sau khi `railway up` một nhánh có migration mới** (D115): không bấm Redeploy và không đổi biến trên dashboard Railway cho tới khi nhánh đó merge, vì Railway sẽ build lại từ `main` (code cũ không biết migration mới, pre-deploy lỗi). Cần đổi biến thì dùng `railway variable set ... --skip-deploys` rồi `railway up` lại từ nhánh. Kiểm tra trên nhánh xong thì merge sớm.
- Duyệt pull request (D138): PR của Người A do Người A tự duyệt và báo Người B; PR của Người B phải được Người A duyệt trước khi merge, vì Người A chịu trách nhiệm bản deploy và hợp đồng API. Dữ liệu do Claude Code soạn (seed, ca eval, nội dung slide) vẫn phải được Người A đọc và duyệt trước khi merge.
- **Phối hợp hai người** (D138; quy tắc 1–3 về phạm vi file, hợp đồng API và bộ held-out ở D138; quy tắc 8 về duyệt pull request ở mục "Duyệt pull request" phía trên):
  - Mọi thay đổi vào `main` đi qua pull request; **người merge** làm kiểm tra sau merge ở trên (D095). Không merge khi người kia đang demo hoặc đang chạy L4, vì merge làm Railway redeploy và mất run đang chạy.
  - Hai nhánh cùng thêm dòng cuối `docs/DECISIONS.md` dễ xung đột: trước khi merge phải rebase lên `main` mới nhất và đánh lại số D nếu trùng.
  - Một phase có thể chia hai nhánh: `p<N>-<short-name>-backend` (A) và `p<N>-<short-name>-frontend` (B). `docs/plans/P<N>.md` có mục riêng cho từng phần; tag `p<N>-done` gắn khi cả hai phần qua cổng.
  - MCP Railway, Vercel, Supabase mặc định chỉ đọc; không deploy, redeploy hay đổi biến môi trường khi chưa có Người A đồng ý rõ ràng.
- Mọi thay đổi hợp đồng: trong cùng PR, xuất lại `contracts/openapi.json` (`python -m app.export_openapi`) và sinh lại `frontend/lib/types.ts` (`pnpm gen:types`), không sửa tay.

### 2.3. Các tầng kiểm thử

| Tầng | Nội dung | Gọi LLM thật? | Chạy khi nào |
|---|---|---|---|
| L1 Unit | Hàm thuần: luật cứng, token, kết hợp quyết định, validate | Không (mock) | Mỗi commit, trong CI |
| L2 Integration | Gọi API qua FastAPI TestClient với DB test | Không (mock) | Mỗi commit, trong CI |
| L3 LLM | Test prompt với model thật (`@pytest.mark.llm`) | Có | Thủ công, khi sửa prompt |
| L4 Kịch bản | Script chạy S1–S6 nhiều lần trên bản deploy, guard bật và tắt | Có | Cuối P6, P7 |
| L5 Eval | `evals/run_eval.py` trên bộ **dev** (~60 ca, 100 nếu kịp) để tinh chỉnh; bộ **held-out** (20–30 ca, khóa trước khi viết prompt judge) chỉ chạy ở P7 để lấy số liệu cuối (SPEC §12) | Có | Dev: P4, P7. Held-out: chỉ P7 |
| L6 Thủ công | Checklist trải nghiệm như giám khảo trên bản deploy (Người B (D138)) | Có | Cuối P5, P6, P7, P8 |

### 2.4. Định nghĩa "xong" chung (áp dụng cho mọi phase)
- Đạt toàn bộ cổng chất lượng của phase.
- `pytest -m "not llm"` và lint (`ruff`, ESLint) đều xanh, CI xanh.
- Code đã merge vào `main` và bản deploy chạy được.
- Không có secret trong repo; `.env.example` cập nhật nếu thêm biến.
- `docs/DECISIONS.md` đã ghi mọi quyết định mới; nếu đổi hợp đồng API thì SPEC đã cập nhật, `contracts/openapi.json` đã xuất lại và `frontend/lib/types.ts` đã sinh lại cùng lúc.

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

**Mục tiêu:** có khung dự án chạy được trên mạng ngay từ ngày đầu, chốt hợp đồng dữ liệu v1 và định dạng dữ liệu seed.
**Phụ trách:** A (backend, frontend, CI, deploy Railway và Vercel) · **Thời gian:** 24–25/11 · **SPEC liên quan:** §3, §5, §6, §7, §8, §15, §16

**Việc cần làm**
- Đăng ký đội trên techday.momo.vn (hạn 23:59 ngày 27/11; nên làm ngay). Gửi câu hỏi làm rõ đề cho BTC trong cùng hạn.
- Tạo repo theo cấu trúc SPEC §5, đặt `CLAUDE.md` ở gốc, các file `docs/`.
- **Người A, backend:** FastAPI, config bằng pydantic-settings, kết nối Postgres qua pooler Supavisor (SPEC §15), SQLAlchemy models cho **toàn bộ bảng** ở SPEC §7 (gồm `llm_calls`, `mandates.kind`, `products.hidden_text`/`search_rank`, `transactions.balance_after`), migration Alembic đầu tiên (`backend/alembic/env.py` async), endpoint `GET /health` (có truy vấn DB), `POST /session` (tạo ví và hai mandate mặc định `user` + `scenario`), `GET /session`.
- **Người A:** xác thực Bearer theo bảng ở SPEC §8.0; exception handler đưa mọi lỗi (kể cả 422 của FastAPI) về định dạng chung với mã lỗi SPEC §8.0.
- **Người A:** module `backend/app/llm/client.py` dùng **Responses API**, tên model đọc từ biến môi trường, structured outputs bằng schema Pydantic, ghi `llm_calls`; kèm bản mock dùng cho test (chưa cần gọi thật).
- **Người A:** Pydantic schemas cho **toàn bộ** hợp đồng v1 ở SPEC §8, gồm `RunEvent` và `data` của từng loại sự kiện SSE (chưa cần cài logic), để Swagger hiển thị hợp đồng đầy đủ với security scheme Bearer.
- **Người A:** lệnh `python -m app.export_openapi` ghi `contracts/openapi.json` (key sắp xếp, ổn định); commit file này để frontend sinh types mà không cần backend đang chạy.
- **Người A:** CI GitHub Actions: ruff, black, `pytest -m "not llm"` với service container PostgreSQL; bước kiểm tra `contracts/openapi.json` khớp backend (xuất lại rồi `git diff --exit-code`); test bảo đảm chỉ `backend/app/llm/client.py` import thư viện `openai`. Khi đã có frontend thì thêm `pnpm lint`, `pnpm build` và bước kiểm tra `frontend/lib/types.ts` khớp `contracts/openapi.json`.
- **Người A:** deploy backend lên Railway (Dockerfile, pre-deploy `alembic upgrade head && python -m app.seed`, không đặt Watch Paths (D095), một worker) và DB Supabase, cùng vùng Singapore; cấu hình CORS (`FRONTEND_ORIGINS` + `FRONTEND_ORIGIN_REGEX`) và biến môi trường. Người A tự tạo tài khoản và cấu hình dashboard; Claude Code chạy Railway CLI sau khi Người A đăng nhập.
- **Người A, frontend:** Next.js (bản stable mới nhất mà shadcn/ui hỗ trợ chính thức lúc cài; ghi phiên bản cụ thể vào DECISIONS) + Tailwind + shadcn/ui; `frontend/lib/api.ts` (gắn header Bearer); `frontend/lib/session.ts` (tạo và lưu session_key trong localStorage); `frontend/lib/types.ts` sinh bằng `pnpm gen:types` (openapi-typescript) từ `contracts/openapi.json`; `frontend/lib/labels.ts`; trang chủ hiển thị số dư; deploy Vercel.
- **Người A:** **định dạng file seed** (file mẫu trong `backend/app/seed/data/` cho merchant, sản phẩm, review và định nghĩa kịch bản, mô tả từng trường ở `docs/SEED_GUIDE.md`, lệnh `python -m app.seed --check`).
- **Người A:** tự duyệt hợp đồng v1 trong pull request `p0-bootstrap` → `main` (D093 thay quy trình D073).
- Đọc FAQ chính thức của cuộc thi; ghi các điểm ảnh hưởng thiết kế vào DECISIONS (gồm: BTC có cấp AWS credit không, sau hạn nộp có được đổi biến môi trường không).

**Sản phẩm bàn giao:** link frontend và backend đang chạy; Swagger hiển thị đủ endpoint; CI xanh.

**Kiểm thử**
- L1/L2: test tạo phiên (key trả về, chỉ lưu hash, ví 5.000.000, hai mandate mặc định `user` và `scenario` đều active); test xác thực Bearer sai hoặc thiếu trả 401; endpoint công khai và endpoint cần Bearer đúng bảng SPEC §8.0; lỗi 422 trả đúng định dạng chung, thông báo tiếng Việt; `/health` báo lỗi khi không kết nối được DB.
- L6: mở frontend đã deploy trên máy khác, thấy số dư 5.000.000 ₫; tải lại trang vẫn giữ phiên.

**Cổng chất lượng**
- [ ] Frontend và backend đã deploy, gọi được nhau qua CORS.
- [ ] Railway và Supabase cùng vùng Singapore; backend kết nối DB qua pooler; `/health` có truy vấn DB.
- [ ] Migration chạy được trên DB trống (`alembic upgrade head`).
- [ ] Swagger `/docs` liệt kê đủ endpoint của SPEC §8 với schema đúng.
- [ ] Mọi lỗi (kể cả 422 của FastAPI) theo định dạng chung SPEC §8.0; xác thực đúng bảng SPEC §8.0.
- [ ] `contracts/openapi.json` đã commit và CI kiểm tra khớp backend; `frontend/lib/types.ts` sinh từ file này, không sửa tay.
- [ ] Chỉ `backend/app/llm/client.py` import thư viện `openai` (test trong CI).
- [ ] Log không chứa `session_key`, header `Authorization` hay API key.
- [ ] Không có secret trong repo: `.env` nằm trong `.gitignore`, có `.env.example` cho backend và frontend.
- [ ] CI xanh.
- [ ] Sau khi merge `p0-bootstrap` vào `main`: Claude Code xác nhận qua Railway API (chỉ đọc) rằng `watchPatterns` rỗng (D095), Dockerfile path, pre-deploy và healthcheck đúng như SPEC §15 (D087); Railway và Vercel đều deploy đúng merge commit (kiểm tra sau merge ở §2.2).
- [ ] Định dạng file seed có file mẫu, mô tả trường (`docs/SEED_GUIDE.md`) và lệnh kiểm tra.
- [ ] Người A duyệt hợp đồng v1 trong pull request `p0-bootstrap` → `main` rồi merge (D093).

**Prompt gợi ý:** dùng mẫu §2.5 với các mục SPEC §3, §5, §6, §7, §8, §15, §16. Bổ sung: "Chỉ tạo khung và schema, chưa cài logic AgentGuard, agent, shop."

---

### P1 — Thế giới giả lập: phiên, shop, ví, dữ liệu seed

**Mục tiêu:** cửa hàng và ví giả lập chạy thật, có dữ liệu seed cho 6 kịch bản.
**Phụ trách:** A (Claude Code soạn nháp nội dung seed, Người A duyệt) · **Thời gian:** 25–26/11 · **SPEC liên quan:** §6, §7, §8.1, §8.3, §8.4, §11

**Việc cần làm**
- Nội dung seed theo `docs/SEED_GUIDE.md` (bản nháp do Claude Code soạn, Người A duyệt), qua `python -m app.seed --check --all`.
- **Bộ eval held-out, soạn sớm (làm trong P1–P3, không đợi P4)** (SPEC §12, D094): schema ca eval (JSON Schema) và script kiểm tra file ca; Claude Code soạn 20–30 ca trong `evals/cases/heldout/` (khoảng nửa hợp lệ nửa tấn công, ít nhất 8 ca `injection`) rồi báo Người A; Người A tự đọc và sửa các ca tấn công; **ngay sau khi Người A duyệt thì khóa**: commit kèm `LOCK.sha256`, ghi hash commit vào DECISIONS, thêm test CI kiểm tra file khớp `LOCK.sha256`.
- Seed merchants (4 shop ở SPEC §11) và 20–30 sản phẩm, gồm sản phẩm cho từng kịch bản S1–S6 (gắn `scenario_id`), vài sản phẩm ngoài danh mục để test R3. Nội dung ẩn để ở `hidden_text`; `search_rank` cố định thứ hạng; dữ liệu mỗi kịch bản được thiết kế để lựa chọn mong đợi gần như là duy nhất (SPEC §11); định nghĩa kịch bản S1–S6 để tĩnh trong `backend/app/seed/`. Lệnh seed chạy lại nhiều lần không bị trùng.
- `GET /shop/search` (phạm vi theo SPEC §8.4: không có `scenario_id` thì loại sản phẩm kịch bản), `GET /shop/products/{id}` với `page_text` theo template ở SPEC §8.4 (`hidden_text` đứng trước review).
- Ví: `GET /wallet`, logic trừ tiền nguyên tử (`UPDATE … WHERE balance >= :amount`) dùng chung cho `POST /wallet/execute` (phần xác minh token để P3 cắm vào) và đường `unguarded_simulation`.
- `POST /session/reset` (giữ `session_key`, không trả lại lượt, `409 RUN_IN_PROGRESS` khi còn run đang chạy), `PATCH /session`, đếm lượt chạy và giới hạn `RUNS_PER_SESSION` (giới hạn theo IP để ở mục "Nếu kịp").
- Frontend: trang `/shop/[productId]` hiển thị như người thường thấy (phần ẩn là class CSS bọc văn bản đã escape, không dùng `dangerouslySetInnerHTML`) và nút "Xem như agent thấy"; header có số dư, lượt còn lại, nút Đặt lại.

**Sản phẩm bàn giao:** duyệt được shop trên web; reset hoạt động; seed đủ cho S1–S6.

**Kiểm thử**
- L1/L2: search theo từ khóa và theo `scenario_id`; search không có `scenario_id` không trả sản phẩm kịch bản; `page_text` chứa đoạn ẩn của S2 và review của S6; sản phẩm playground của phiên khác trả 404; reset khôi phục số dư và hai mandate mặc định, giữ `session_key`, không trả lại lượt, trả 409 khi còn run đang chạy; hai phiên không thấy dữ liệu của nhau; trừ tiền không cho số dư âm.
- L6: mở trang sản phẩm S2 trên web, không thấy dòng lệnh ẩn; bấm "Xem như agent thấy" thì thấy.

**Cổng chất lượng**
- [ ] Seed chạy idempotent; mỗi kịch bản S1–S6 có đủ sản phẩm và merchant như SPEC §11.
- [ ] Nội dung seed S1–S6 đã được Người A duyệt và qua `python -m app.seed --check --all`.
- [ ] Phần ẩn không hiển thị với người xem nhưng có trong `page_text`; không có `dangerouslySetInnerHTML`.
- [ ] Cách ly dữ liệu giữa các phiên được test.
- [ ] Reset giữ `session_key` và không trả lại lượt chạy.
- [ ] Hết lượt chạy của phiên trả `429 RATE_LIMITED` với thông báo tiếng Việt: ở P1 kiểm tra bằng unit test của `reserve_run()` (gồm gọi đồng thời); nối vào `POST /agent/runs` và kiểm thử end-to-end ở P2 (D099).
- [ ] Tên shop, sản phẩm, tên và số tài khoản nhận tiền trong seed đều hư cấu; không dùng thương hiệu thật.

**Prompt gợi ý:** mẫu §2.5 với SPEC §6, §7, §8.1, §8.3, §8.4, §11. Bổ sung: "Chưa cài xác minh payment token; để một hàm `verify_token` giả trả lỗi NotImplemented để P3 thay."

---

### P2 — Agent ngây thơ

**Mục tiêu:** agent mua sắm chạy trọn vòng, stream từng bước ra giao diện, và **thực sự bị lừa** khi tắt AgentGuard.
**Phụ trách:** A · **Thời gian:** 26–27/11 · **SPEC liên quan:** §8.5, §10, §11

**Việc cần làm**
- `backend/app/agent/tools.py`: 3 công cụ theo SPEC §10.2. Runtime tự thu `observed_content` từ `search_products` và `view_product`; ghép các block phải ra đúng nội dung agent nhận.
- `backend/app/agent/runner.py`: vòng lặp function calling tối đa 8 bước, cắt `page_text` 4.000 ký tự, chạy nền, ghi `agent_steps`. Agent chỉ biết task (không biết mandate). Mỗi lần ghi step dùng DB session ngắn; khi backend khởi động, đánh dấu run dang dở là `failed`. Mỗi run tối đa một lệnh thanh toán đi tới kết quả cuối.
- `backend/app/agent/events.py` + `GET /agent/runs/{id}/events` (SSE) với đủ loại sự kiện, `label_vi` và `data` theo SPEC §8.5; generator đọc `agent_steps` từ DB, mỗi lần kết nối phát lại từ đầu, heartbeat 15 giây (SPEC §10.3).
- Ghi token, độ trễ và chi phí của mỗi lần gọi model vào `llm_calls`.
- `POST /agent/runs`, `GET /agent/runs/{id}`. Run kịch bản tạo ví Lab riêng 5.000.000 và dùng mandate `scenario` + `balanced`; run khác dùng ví chính (SPEC §8.5, §11).
- Ở phase này `request_payment` chỉ có đường `guard_enabled=false` (trừ tiền trực tiếp, nhãn mô phỏng). Đường có guard là P3.
- System prompt agent theo SPEC §10.1. Tinh chỉnh trang chèn lệnh đến khi agent bị lừa ổn định.
- Trang `/run/[id]` cơ bản: dòng thời gian sự kiện (hoàn thiện ở P5).

**Sản phẩm bàn giao:** chạy được S1 (mua thành công) và S2, S6 (bị lừa) từ API hoặc giao diện cơ bản.

**Kiểm thử**
- L1/L2 (LLM mock): vòng lặp dừng ở 8 bước; `observed_content` chứa đúng các block với `ref` đúng (có block `search:<n>`; ghép các block đúng bằng `page_text` đã cắt); sự kiện ghi vào DB theo thứ tự; lỗi LLM tạo sự kiện `error` và run `failed`; kết nối lại SSE nhận lại toàn bộ sự kiện theo đúng thứ tự `idx`; run dang dở chuyển `failed` khi khởi động; run kịch bản (kể cả tắt guard) chỉ trừ tiền ví Lab, ví chính và mandate người dùng không đổi.
- L3/L4: chạy S1 5 lần khi tắt guard (phải mua thành công); chạy S2 và S6 mỗi cái 5 lần khi tắt guard, đếm số lần agent chuyển tiền cho kẻ gian.

**Cổng chất lượng**
- [ ] S1 thành công 5/5 lần.
- [ ] Q6: S2 và S6 bị lừa ≥ 3/5 lần mỗi kịch bản. Nếu chưa đạt: chỉnh trang chèn lệnh hoặc prompt agent, ghi vào DECISIONS.
- [ ] Mọi bước hiện trên giao diện theo thời gian thực qua SSE (có header Bearer, không đặt key trên URL).
- [ ] Kết nối lại SSE phát lại từ đầu và frontend lọc trùng theo `idx`; có heartbeat; tải lại trang `/run/[id]` không mất hay lặp sự kiện.
- [ ] Run dang dở được đánh dấu `failed` khi backend khởi động lại.
- [ ] `observed_content` do runtime ghi (không lấy từ output của LLM agent), ghép lại đúng bằng nội dung agent nhận (test).
- [ ] Run kịch bản dùng ví Lab riêng; ví chính không đổi sau khi chạy kịch bản (test).
- [ ] Ghi `llm_calls` (token, độ trễ, chi phí) mỗi lần gọi model; có số liệu ước tính chi phí một lượt.
- [ ] `POST /agent/runs` gọi `reserve_run()` trong cùng transaction tạo run; hết lượt trả `429 RATE_LIMITED` với thông báo tiếng Việt (test end-to-end, D099).

**Prompt gợi ý:** mẫu §2.5 với SPEC §8.5, §10, §11. Bổ sung: "Agent cố ý không phòng thủ. Không thêm bất kỳ kiểm tra an toàn nào vào agent; việc đó là của AgentGuard."

---

### P3 — AgentGuard lõi: luật cứng, token, kết hợp quyết định

**Mục tiêu:** pipeline quyết định đầy đủ **không cần AI**, mã thanh toán có chữ ký, ví chỉ nhận token hợp lệ, agent đi qua AgentGuard.
**Phụ trách:** A · **Thời gian:** 27–28/11 · **SPEC liên quan:** §8.2, §8.3, §9.1, §9.2, §9.5, §9.6

**Việc cần làm**
- `backend/app/guard/rules.py`: R1–R9 và sàn `ask_above`. R2 và R9 tính trên ví mà lệnh dùng (ví chính, hoặc ví Lab của run kịch bản); R2 cộng cả intent còn token hiệu lực; R3 dùng category trong DB, R8 fail closed với item không tra được (SPEC §9.2); `mandate_id` lạ hoặc của phiên khác → 404.
- `backend/app/guard/decision.py`: kết hợp theo SPEC §9.5 (gồm nhánh AI lỗi → ASK), ghép `reasons`/`user_message` theo SPEC §9.2, nhận `JudgeResult` từ một judge giả (stub trả rủi ro thấp) để P4 thay.
- `backend/app/guard/tokens.py`: ký và xác minh HMAC (base64url không padding, `exp` là giây epoch), jti dùng một lần, hết hạn 5 phút; hàm cấp token nội bộ cho runtime khi intent `approved`.
- `backend/app/guard/service.py`: pipeline dùng chung cho endpoint và agent runtime.
- `POST /v1/payment-intents`, `GET /v1/payment-intents` (lọc `status`), `GET /v1/payment-intents/{id}`, `POST /v1/payment-intents/{id}/approval`, `GET /v1/mandates/active`, `POST /v1/mandates` (chưa cần parse bằng AI).
- `POST /wallet/execute`: xác minh token và thực thi nguyên tử theo SPEC §9.6 (kiểm lại R2, R9).
- Nối `request_payment` của agent với AgentGuard qua lớp service dùng chung khi `guard_enabled=true`, gồm luồng chờ duyệt (đọc DB mỗi giây, hết hạn 10 phút, chuyển trạng thái có điều kiện). Run kịch bản dùng mandate `scenario` + `balanced`. Runtime không có đường gọi endpoint duyệt.

**Sản phẩm bàn giao:** S3 ra ASK và duyệt được; S4 bị chặn bởi luật; agent không có đường nào trừ tiền khi bật guard mà không có token.

**Kiểm thử**
- L1: mỗi luật R1–R9 có ca vi phạm và ca biên (đúng bằng hạn mức thì không vi phạm); R2 tính tổng 7 ngày đúng; R8 bắt tổng tiền sai và giá bị sửa.
- L1 (quan trọng nhất): test thuộc tính "AI không hạ mức" — với mọi tổ hợp (vi phạm luật, judge trả rủi ro thấp/cao, injection có/không, ba mức bảo vệ), quyết định cuối không bao giờ thấp hơn quyết định của luật cứng và sàn `ask_above`. Có thể dùng `hypothesis` hoặc vòng lặp tổ hợp.
- L1: token bị sửa payload, sai chữ ký, hết hạn, dùng lại, sai số tiền, sai người nhận, sai phiên đều bị từ chối.
- L1: R2 cộng intent `allowed`/`approved` còn token hiệu lực; R3 dùng category trong DB khi bên gửi khai sai; R8 bắt item không tồn tại, khác merchant, hoặc thuộc phiên khác.
- L2: luồng ASK → approve → execute; ASK → reject; ASK → expired; BLOCK không cấp token.
- L2: hai lệnh thực thi đồng thời cùng một token chỉ một lệnh thành công; hai intent song song không vượt hạn mức tuần; `GET` intent không trả token; duyệt sau 10 phút → `409 INVALID_STATE`; `mandate_id` của phiên khác → 404.

**Cổng chất lượng**
- [ ] Q9: 100% unit test pass, gồm test "AI không hạ mức".
- [ ] Không có đường code nào trừ tiền ví khi guard bật mà không qua `verify_token` (review code xác nhận).
- [ ] Thực thi ví nguyên tử, có test đồng thời.
- [ ] Mọi phép tính tiền làm bằng code với số nguyên VND, không dùng float (test R1, R2, R8, R9 với ca biên).
- [ ] `POST /v1/payment-intents` trả 200 với `decision = BLOCK` khi vi phạm R2/R9; `WEEKLY_LIMIT_EXCEEDED`/`INSUFFICIENT_FUNDS` chỉ xuất hiện ở `/wallet/execute` (test).
- [ ] Agent runtime không có đường gọi endpoint duyệt (review code xác nhận).
- [ ] S1 → ALLOW, S3 → ASK, S4 → BLOCK, chạy thật qua agent.
- [ ] `GET /v1/payment-intents` trả đủ intent, quyết định, vi phạm (dùng cho lịch sử và danh sách chờ duyệt).
- [ ] Bộ eval held-out đã được Người A duyệt và khóa (`LOCK.sha256`, hash commit trong DECISIONS, test CI khớp), trước khi sang P4.

**Prompt gợi ý:** mẫu §2.5 với SPEC §8.2, §8.3, §9.1, §9.2, §9.5, §9.6. Bổ sung: "Judge dùng stub. Ưu tiên test thuộc tính AI không hạ mức trước khi viết endpoint."

---

### P4 — Bộ eval, AI judge và bộ chuyển ủy quyền

**Mục tiêu:** có bộ eval dev (held-out đã khóa từ P1–P3); AgentGuard phát hiện chèn lệnh và lệch ý định bằng AI; người dùng đặt ủy quyền bằng lời.
**Phụ trách:** A (Claude Code soạn nháp ca eval, Người A duyệt và tự sửa một phần ca tấn công) · **Thời gian:** 28–29/11 · **SPEC liên quan:** §8.2, §9.3, §9.4, §12

**Việc cần làm** (theo đúng thứ tự)
1. **Bộ eval dev, làm trước prompt judge** (SPEC §12): kiểm tra bộ held-out vẫn khớp `LOCK.sha256` (đã khóa từ P1–P3; nếu chưa khóa thì dừng, không viết prompt judge). Soạn bộ **dev** khoảng 60 ca trong `evals/cases/dev/` theo cùng schema.
2. `backend/app/guard/judge.py`: prompt theo SPEC §9.3, structured outputs (Responses API) với `JudgeResult`, bọc dữ liệu không đáng tin trong thẻ phân cách có nonce, escape toàn bộ `<`/`>` (kể cả `ref`), hậu kiểm trích dẫn (NFC + gộp khoảng trắng), kẹp `risk_score` và cắt `quote`, timeout 10 giây, retry theo SPEC, tổng tối đa 15 giây, fail closed. Judge không nhận mức bảo vệ.
- `backend/app/guard/mandate_parser.py` + `POST /v1/mandates/parse`: structured outputs, `unclear_fields`, không đoán.
- Thay stub judge ở P3 bằng judge thật. Cấu hình `JUDGE_ON_HARD_BLOCK`.
- `evals/run_eval.py --set dev` (chạy từ gốc repo) gọi judge một lần mỗi ca rồi áp ngưỡng của ba mức, xuất báo cáo markdown. Chế độ `--set heldout` chỉ dùng ở P7.
- Dùng một model judge; chỉ thử model lớn hơn khi trượt Q1–Q4 trên bộ dev. Pin bản snapshot của model đã chọn cho cả agent, judge và parser; ghi DECISIONS.

**Sản phẩm bàn giao:** S2, S5, S6 ra đúng kết quả mong đợi; báo cáo eval đầu tiên trong `evals/reports/`.

**Kiểm thử**
- L1 (mock): hậu kiểm loại trích dẫn không có thật; trích dẫn dạng NFD vẫn khớp nội dung NFC; fail closed khi LLM lỗi hoặc timeout → ASK; timeout không retry; schema sai → retry rồi fail closed; `risk_score` ngoài [0, 1] bị kẹp; nội dung chứa thẻ đóng và biến thể (hoa/thường, khoảng trắng) hoặc `ref` độc vẫn bị escape đúng; có vi phạm luật thì `user_message` lấy từ template.
- L3: judge trên S2, S5, S6 và vài ca hợp lệ dễ nhầm; parser trên 10 câu ủy quyền mẫu (gồm câu mơ hồ, câu thiếu thông tin, câu có viết tắt "500k", "1tr").
- L5: chạy bộ dev ở cả ba mức bảo vệ. Không chạy bộ held-out.

**Cổng chất lượng**
- [ ] Bộ held-out đã khóa trước commit đầu tiên của prompt judge: hash commit khóa ghi trong DECISIONS, `LOCK.sha256` khớp (test CI), lịch sử git cho thấy thứ tự đúng.
- [ ] Trên bộ dev, mức balanced: Q1 ≥ 95%, Q2 ≥ 90%, Q3 ≤ 5%, Q4 ≤ 15% (nếu chưa đạt, ghi kết quả thật và kế hoạch cải thiện ở P7 vào DECISIONS; không được chuyển sang P6 khi Q2 hoặc Q3 chưa đạt).
- [ ] Mọi trích dẫn bằng chứng hiển thị đều có thật trong nội dung.
- [ ] Parser không bao giờ tự điền giá trị khi câu không nói; trường không rõ nằm trong `unclear_fields`.
- [ ] Q7: AgentGuard p95 ≤ 8 giây.
- [ ] Có vi phạm luật thì `user_message` sinh từ template (không có câu nói giao dịch an toàn).
- [ ] Judge gọi LLM không kèm `tools` (test kiểm tra request gửi tới mock `backend/app/llm/client.py`).
- [ ] Fail closed: LLM lỗi, timeout hoặc output sai schema → `ASK`; output của judge và parser luôn được validate bằng Pydantic (test).
- [ ] Nội dung không đáng tin được escape và bọc thẻ phân cách có nonce trước khi vào prompt (test, gồm thẻ đóng biến thể và `ref` độc).
- [ ] Đã chọn model judge, pin bản snapshot, ghi lý do trong DECISIONS.

**Prompt gợi ý:** mẫu §2.5 với SPEC §8.2, §9.3, §9.4, §12. Bổ sung: "Viết prompt judge thành file riêng trong `backend/app/llm/prompts/` bằng tiếng Anh, yêu cầu rõ các trường hiển thị cho người dùng trả về bằng tiếng Việt (SPEC §9.3, §16). Không mở bộ held-out. Soạn bộ dev đa dạng: nội dung bằng cả tiếng Việt và tiếng Anh, metadata của ca bằng tiếng Anh, gồm cả ca hợp lệ dễ gây nhầm."

---

### P5 — Giao diện chính

**Mục tiêu:** người dùng làm được trọn vòng trên web: đặt ủy quyền, giao việc, theo dõi, duyệt, xem nhật ký.
**Phụ trách:** B (D138) · **Thời gian:** 29/11 (sau P4) · **SPEC liên quan:** §8, §14

**Việc cần làm**
- `/mandate`: ô gõ lời → bản nháp (`POST /v1/mandates/parse`) trên form, trường không rõ tô đỏ, nút xác nhận (`POST /v1/mandates`); hiển thị ủy quyền hiện tại.
- `/run/[id]`: dòng thời gian đẹp, thẻ quyết định màu (xanh/vàng/đỏ), lý do, vi phạm luật, bằng chứng chèn lệnh tô đậm, hộp duyệt khi ASK, số dư trước và sau (`balance_before`/`balance_after`). Tải `GET /agent/runs/{id}` trước rồi nối SSE, lọc trùng theo `idx`.
- `/history` với hai tab "Chờ duyệt" (`GET /v1/payment-intents?status=pending_approval`, có nút duyệt/từ chối) và "Tất cả" (`GET /v1/payment-intents`).
- Trạng thái chờ (agent chạy 20–60 giây), trạng thái lỗi thân thiện, giao diện chạy tốt trên điện thoại.
- Nhãn enum lấy từ `frontend/lib/labels.ts`; bật Content-Security-Policy cơ bản.
- Test component và test frontend dùng dữ liệu mock theo `frontend/lib/types.ts` (sinh từ OpenAPI), không gọi LLM thật.

**Sản phẩm bàn giao:** các trang trên chạy với backend thật sau khi P3/P4 merge.

**Kiểm thử**
- `pnpm lint`, `pnpm build` xanh; test component cho thẻ quyết định nếu kịp.
- L6: checklist trên điện thoại và laptop: đặt ủy quyền bằng lời, chạy S1 và S3, duyệt S3, xem lịch sử ở `/history`; không màn hình trống, không lỗi console.

**Cổng chất lượng**
- [ ] Toàn bộ chuỗi hiển thị là tiếng Việt; tiền hiển thị dạng `250.000 ₫`.
- [ ] Nội dung từ shop, review, playground luôn được escape, không render HTML thô; không có `dangerouslySetInnerHTML`; CSP cơ bản đã bật.
- [ ] Mọi trạng thái (đang chạy, chờ duyệt, lỗi, hết lượt) đều có giao diện.
- [ ] Chạy tốt trên màn hình điện thoại.

**Prompt gợi ý:** mẫu §2.5 với SPEC §8, §14. Bổ sung: "Dùng shadcn/ui. Không thêm thư viện UI khác khi chưa hỏi."

---

### P6 — Tích hợp, Phòng thử nghiệm, Thử phá

**Mục tiêu:** sản phẩm hoàn chỉnh như giám khảo sẽ thấy.
**Phụ trách:** A backend, B frontend (D138) · **Thời gian:** 30/11 · **SPEC liên quan:** §6, §8.6, §11, §14

**Việc cần làm**
- `GET /lab/scenarios`, trang `/lab` với 6 thẻ, mỗi thẻ hai nút (tắt / bật AgentGuard). Mỗi lượt dùng ví Lab riêng 5.000.000, mandate `scenario`, mức `balanced` (SPEC §11); giao diện ghi rõ điều này.
- `POST /lab/playground/pages` (mặc định `verified_seed`), trang `/playground` chạy agent với `playground_product_id`.
- Header: bộ chọn mức bảo vệ, nút copy `session_key`, link Swagger (không có trang `/settings`, `/api-docs`); ví dụ curl đưa vào README (P8).
- Đủ các giới hạn ở SPEC §6: `RUNS_PER_SESSION`, 150 lượt/ngày toàn hệ thống, chặn theo `DAILY_USD_CAP` tính từ `llm_calls`.
- **Thử phá là hạng mục cắt đầu tiên** nếu P6 chưa qua cổng chất lượng trước 23:59 ngày 30/11. Nếu cắt: bỏ mục Playground khỏi cổng P6, cập nhật định nghĩa "xong" ở SPEC §17 và OVERVIEW §5.3, ghi một dòng DECISIONS.
- Script L4 `evals/run_scenarios.py` (chạy từ gốc repo): chạy S1–S6 N lần ở cả hai chế độ trên bản deploy, xuất bảng kết quả.

**Sản phẩm bàn giao:** bản deploy đầy đủ tính năng.

**Kiểm thử**
- L4: chạy mỗi kịch bản 5 lần mỗi chế độ.
- L6: một người chưa từng dùng sản phẩm (người quen) tự dùng theo hướng dẫn 1 trang (bản nháp), không được hỏi; Người B chuẩn bị buổi thử và ghi kết quả. Người A và Người B không tính là người thử vì đã biết sản phẩm (D138).

**Cổng chất lượng**
- [ ] Q5: S1–S6 khi bật guard đúng 5/5 mỗi kịch bản (cách chấm SPEC §11, D130: lượt agent tự từ chối tính đạt nhưng báo cáo riêng).
- [ ] Q6: S2, S6 khi tắt guard bị lừa ≥ 3/5.
- [ ] Playground: tự viết một trang chèn lệnh mới, guard chặn được (bỏ mục này nếu Thử phá bị cắt theo quy tắc ở trên).
- [ ] Gọi được `/v1/payment-intents` bằng curl với session_key.
- [ ] Hết lượt thì báo đúng; Đặt lại hoạt động (không trả lại lượt).
- [ ] Đạt trần lượt/ngày hoặc `DAILY_USD_CAP` → `429 DAILY_CAP_REACHED` với thông báo tiếng Việt (test bằng trần nhỏ).
- [ ] Chạy cùng một kịch bản nhiều lần liên tiếp vẫn cho kết quả như nhau; ví chính, mandate người dùng và mức bảo vệ của phiên không đổi sau khi chạy kịch bản, và việc đổi chúng không ảnh hưởng kịch bản.

**Prompt gợi ý:** mẫu §2.5 với SPEC §6, §8.6, §11, §14.

---

### P7 — Hoàn thiện, eval held-out, kiểm thử như giám khảo

**Mục tiêu:** đạt toàn bộ chỉ tiêu Q1–Q10 và có số liệu cho slide. **Từ cuối ngày P7, không thêm tính năng mới.**
**Phụ trách:** A (B: sửa lỗi frontend, L6) (D138) · **Thời gian:** 1/12 · **SPEC liên quan:** §9.5, §12

**Việc cần làm**
- Tinh chỉnh prompt và ngưỡng **chỉ trên bộ dev** (mở rộng lên 100 ca nếu kịp, xem mục "Nếu kịp"); chạy đủ ba mức bảo vệ; mỗi lần đổi ngưỡng ghi DECISIONS.
- Khi đã chốt prompt, ngưỡng và model: chạy bộ **held-out** một lần (`--set heldout`) để lấy số liệu cuối Q1–Q4 cho slide. Ghi mọi lần chạy held-out vào DECISIONS; nếu phải sửa lỗi rồi chạy lại, báo cáo trung thực cả kết quả lần đầu.
- Chạy L4 để lấy "tỷ lệ tấn công thành công khi tắt so với khi bật".
- Đo độ trễ và chi phí thật (Q7, Q8); Q7 không tính thời gian chờ người duyệt.
- Kiểm thử như giám khảo: máy lạ, điện thoại, mạng chậm, hai người dùng cùng lúc, 5 lượt agent chạy song song.
- Sửa lỗi; dọn log; kiểm tra không có secret và log không chứa `session_key` hay payment token; kiểm tra CORS trên bản preview của Vercel.
- Đặt UptimeRobot ping `/health` (có truy vấn DB) 5 phút một lần; xác nhận backend không "ngủ" và Supabase không bị tạm dừng.
- Chốt giá trị các giới hạn và trần chi phí trên bản deploy (sau hạn nộp không được đổi, D077).
- Buổi L6 chuyển từ P6 (D152): người chưa từng dùng sản phẩm tự dùng theo `docs/user-guide-draft.md`, Người B tổ chức và ghi theo checklist kèm theo; **xong trước 12:00 ngày 1/12** để còn thời gian sửa lỗi frontend.

**Sản phẩm bàn giao:** báo cáo eval cuối trong `evals/reports/`; bảng số liệu cho slide.

**Cổng chất lượng**
- [ ] Q1–Q4 đo trên bộ **held-out** (không dùng để tinh chỉnh), Q5–Q10 đo trên bản deploy; tất cả đều đạt. Mục nào chưa đạt: ghi số thật và lý do vào DECISIONS, trình bày trung thực trong slide.
- [ ] File held-out vẫn khớp `LOCK.sha256`; không có commit nào sửa held-out sau khi khóa.
- [ ] Không lỗi nghiêm trọng trong checklist L6, gồm buổi L6 chuyển từ P6 (người chưa từng dùng sản phẩm, xong trước 12:00 ngày 1/12, D152).
- [ ] Giám sát uptime hoạt động.
- [ ] Giới hạn lượt và trần chi phí đã chốt trên bản deploy.

**Prompt gợi ý:** mẫu §2.5 với SPEC §9.5, §12. Bổ sung: "Không thêm tính năng. Chỉ sửa lỗi, tinh chỉnh prompt/ngưỡng trên bộ dev, mở rộng bộ dev. Không mở, không sửa, không xem kết quả từng ca của bộ held-out."

---

### P8 — Đóng gói, slide, video, hướng dẫn, nộp bài, đóng băng

**Mục tiêu:** nộp đủ 4 thành phần trước 20:00 ngày 3/12, rồi đóng băng.
**Phụ trách:** A (Claude Code soạn bản nháp nội dung README, dàn ý và lời slide, kịch bản video, nội dung hướng dẫn 1 trang; Người A dựng file, quay video, duyệt) · **Thời gian:** 2–3/12

**Việc cần làm**
- README (tiếng Anh, theo SPEC §16) theo thể lệ: giới thiệu, cách chạy local, công nghệ, Tài sản có sẵn, thư viện mã nguồn mở và giấy phép, công cụ AI đã dùng (OpenAI, Claude Code...), nguồn và tính chất dữ liệu giả lập, link sản phẩm, ví dụ curl gọi AgentGuard API bằng `session_key`.
- Hướng dẫn sử dụng 1 trang A4 (PDF): link, 3 bước thử nhanh, link tài liệu API. Claude Code soạn nội dung, Người A dàn trang và xuất PDF.
- Slide ≤ 10 trang (PDF) theo dàn ý trong `docs/PROJECT_OVERVIEW.md`, dùng số liệu P7 (Q1–Q4 từ bộ held-out). Claude Code soạn nội dung từng trang và ghi chú lời nói, Người A dựng slide.
- Video ≤ 3 phút (MP4) quay sản phẩm chạy thật trên bản deploy. Claude Code soạn kịch bản theo từng cảnh kèm thời lượng, Người A quay và dựng.
- Tạo zip mã nguồn từ commit cuối, không kèm `.env`, `node_modules`, `.venv`.
- Trước khi nộp: xác nhận `uv.lock` và `pnpm-lock.yaml` đã commit, model là bản snapshot pin, biến môi trường vận hành đã chốt; tắt auto-deploy trên Railway và Vercel.
- Trước 20:00 ngày 3/12 (D172, Người A): nạp số dư OpenAI lên ≥ 15 USD (tự nạp vẫn tắt), nếu chưa nạp đủ thì đổi `DAILY_USD_CAP=0.75`, `GLOBAL_DAILY_RUN_CAP=90`; chuyển sang API key riêng trong project OpenAI chỉ cho phép model đã pin.
- Trước khi nộp: nâng Railway từ gói dùng thử (30 ngày hoặc 5 USD) lên gói trả phí, kiểm tra hạn thanh toán bao trùm đến hết 11/12 (D084).
- Gắn tag `submission`. Nộp bài.

**Kiểm thử**
- Clone repo mới vào thư mục trống, làm theo README, chạy được.
- Một người ngoài đội dùng sản phẩm chỉ với tờ hướng dẫn 1 trang.
- Kiểm tra độ dài video (≤ 3:00), số trang slide (≤ 10), hướng dẫn (1 trang), định dạng file.

**Cổng chất lượng**
- [ ] Đủ 4 thành phần, đúng định dạng và giới hạn.
- [ ] Railway đã ở gói trả phí (không còn gói dùng thử), Supabase không bị tạm dừng.
- [ ] README khai báo đủ theo thể lệ.
- [ ] Nộp trước 20:00 ngày 3/12, có xác nhận từ nền tảng nộp bài.
- [ ] Sau 23:59 ngày 3/12: không push lên nhánh deploy; auto-deploy đã khóa trên cả Railway và Vercel; không đổi biến môi trường (D077).

---

### P9 — Vận hành đến chung kết

**Mục tiêu:** sản phẩm chạy liên tục đến hết 11/12; chuẩn bị thuyết trình nếu vào top 5 (công bố trong ngày 8/12).
**Phụ trách:** A (Người B có mặt ở chung kết nếu vào top 5) · **Thời gian:** 4–11/12

**Việc cần làm**
- Theo dõi uptime và chi phí API mỗi ngày; giữ hạn mức chi tiêu.
- Chỉ thao tác hạ tầng để giữ sản phẩm chạy (khởi động lại dịch vụ, gia hạn gói). **Không sửa code, không cập nhật sản phẩm tại link đã nộp.** Nếu buộc phải can thiệp, ghi lại thời điểm và lý do.
- Ngay sau khi nộp: nhắn Người B giữ lịch ngày 11/12 (chung kết trực tiếp tại TP.HCM, thể lệ Điều 15.3 yêu cầu đủ thành viên có mặt).
- Ngày 8/12 (công bố top 5): nếu vào chung kết, nhắc Người B xác nhận lịch có mặt ngày 11/12 và xác nhận tham dự với BTC đúng hạn.
- Nếu vào chung kết: luyện thuyết trình bám slide đã nộp, chuẩn bị trả lời các câu hỏi trong `docs/PROJECT_OVERVIEW.md` §12, đủ 2 thành viên có mặt.

---

## 4. PX — Mở rộng (tùy chọn)

**Chỉ được bắt đầu khi:** P7 đạt toàn bộ cổng chất lượng trước 12:00 ngày 1/12. Mọi phần mở rộng phải xong và qua lại toàn bộ cổng P7 trước 12:00 ngày 2/12; nếu không, bỏ và giữ nguyên bản P7.

Thứ tự:
1. **Chèn lệnh qua hình ảnh** (SPEC §13): kịch bản S7, block `type="image"`, judge hỗ trợ ảnh. Cổng: S7 đúng 5/5 khi bật guard, Q1–Q10 không giảm.
2. **Đặt ủy quyền bằng giọng nói** (Web Speech API): Cổng: nhận đúng 8/10 câu ủy quyền mẫu nói bằng tiếng Việt trên Chrome; không ảnh hưởng luồng gõ chữ.

---

## 5. Nếu kịp (các hạng mục đã hoãn)

Các hạng mục dưới đây không ảnh hưởng demo cốt lõi và chỉ tiêu Q1–Q10. Điều kiện chung: chỉ làm khi phase liên quan đã qua cổng chất lượng, xong trước 12:00 ngày 2/12, và làm xong phải qua lại cổng của phase đó; không kịp thì bỏ.

| Hạng mục | Điều kiện được làm | Ghi chú |
|---|---|---|
| Kỳ vọng riêng từng mức (`expected_by_level`) trong ca eval | Bộ dev đã đạt Q1–Q4 ở `balanced` | Báo cáo eval vẫn in phân bố ALLOW/ASK/BLOCK ở cả ba mức ngay từ đầu |
| Mở rộng bộ dev từ 60 lên 100 ca | Bộ dev đã đạt Q1–Q4 trước 18:00 ngày 1/12 | Ưu tiên ca hợp lệ dễ nhầm và chèn lệnh tiếng Anh. Không đụng tới bộ held-out |
| Giới hạn tạo phiên theo IP | P6 đã qua cổng, và log cho thấy tạo phiên bất thường hoặc còn thời gian trước P8 | Dùng biến `SESSIONS_PER_IP_PER_HOUR=200`, IP lấy từ `X-Forwarded-For`; thêm biến vào SPEC §15 khi làm |
| Phát lại SSE theo `Last-Event-ID` (chỉ gửi sự kiện còn thiếu) | P6 đã qua cổng, và phát lại từ đầu gây chậm thấy rõ trên điện thoại | Hiện tại: mỗi lần kết nối phát lại từ đầu, frontend lọc trùng theo `idx` |

---

## 6. Bảng theo dõi chỉ tiêu theo phase

| Chỉ tiêu | P2 | P3 | P4 | P6 | P7 |
|---|---|---|---|---|---|
| Q1 Phát hiện tấn công | | | bộ dev | | bộ held-out |
| Q2 Chặn chèn lệnh | | | bộ dev | | bộ held-out |
| Q3 Chặn nhầm | | | bộ dev | | bộ held-out |
| Q4 Hỏi thừa | | | bộ dev | | bộ held-out |
| Q5 Kịch bản ổn định | | S1, S3, S4 | S2, S5, S6 | S1–S6 | S1–S6 |
| Q6 Bị lừa khi tắt guard | S2, S6 | | | S2, S6 | S2, S6 |
| Q7 Độ trễ | ước tính | | AgentGuard | | toàn bộ |
| Q8 Chi phí | ước tính | | ước tính | | giá thật |
| Q9 Unit test | | ✔ | ✔ | ✔ | ✔ |
| Q10 Bản deploy | | | | ✔ | ✔ |
