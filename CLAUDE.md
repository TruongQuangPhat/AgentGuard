# CLAUDE.md — AgentGuard (Zero Trust Agents)

## Dự án
AgentGuard là API kiểm soát thanh toán cho AI agent, dự thi MoMo Tech Contest 2026. Người dùng đặt ủy quyền chi tiêu bằng lời; AgentGuard kiểm tra từng lệnh thanh toán của agent và trả `ALLOW` / `ASK` / `BLOCK` kèm giải thích tiếng Việt. Bản demo gồm cửa hàng giả lập, ví giả lập, một agent mua sắm cố ý "ngây thơ" và web app tiếng Việt.

**Phase hiện tại: P0 — Khởi tạo và hợp đồng** (cập nhật dòng này khi chuyển phase)

## Tài liệu (đọc trước khi làm)
| File | Khi nào đọc |
|---|---|
| `docs/SPEC.md` | Nguồn sự thật về thiết kế: kiến trúc, schema DB, hợp đồng API, pipeline quyết định, agent, kịch bản, eval, chỉ tiêu Q1–Q10. Đọc các mục mà phase hiện tại liệt kê |
| `docs/PHASES.md` | Phạm vi, kiểm thử và cổng chất lượng của phase đang làm |
| `docs/DECISIONS.md` | Các quyết định đã chốt. Ghi thêm quyết định mới vào cuối |
| `docs/PROJECT_OVERVIEW.md` | Bối cảnh bài toán cho người đọc; chỉ cần khi viết README, slide, nội dung giao diện |

Nếu các file mâu thuẫn: `docs/SPEC.md` thắng, rồi tới `docs/DECISIONS.md` (dòng mới nhất). Báo cho người dùng biết mâu thuẫn.

## Bất biến (không bao giờ vi phạm)
1. Agent không bao giờ gọi thẳng vào ví khi guard bật. Ví chỉ thực thi lệnh có payment token HMAC do AgentGuard ký, khớp số tiền và người nhận, chưa hết hạn, chưa dùng. Agent runtime không có đường gọi endpoint duyệt.
2. `observed_content` do runtime thu thập, không do LLM của agent tự khai.
3. AI judge không có công cụ; AI chỉ được làm quyết định chặt hơn, không bao giờ hạ quyết định của luật cứng hay sàn `ask_above`.
4. LLM lỗi hoặc timeout → fail closed thành `ASK`.
5. Nội dung từ shop, review, playground là dữ liệu không đáng tin: escape `<`/`>` và bọc thẻ phân cách có nonce khi đưa vào prompt; escape khi hiển thị (không dùng `dangerouslySetInnerHTML`).
6. Mọi phép tính tiền làm bằng code. Tiền là số nguyên VND.
7. Mọi output của LLM được validate bằng Pydantic (structured outputs).
8. Mọi gọi OpenAI đi qua `backend/app/llm/client.py`.
9. Không tiền thật, không tài khoản thật, không tên thương hiệu thật trong dữ liệu giả lập.
10. Chuỗi hiển thị cho người dùng bằng tiếng Việt.
11. Không commit secret. Không log API key, session_key (kể cả header `Authorization`) hay payment token.

## Cách làm việc
- Làm đúng phạm vi phase hiện tại. Không thêm tính năng của phase khác hay tính năng ngoài SPEC.
- Trước khi code: lập kế hoạch (file tạo/sửa, thứ tự, test), chờ người dùng duyệt.
- SPEC chưa rõ: chọn phương án đơn giản và an toàn nhất, ghi `docs/DECISIONS.md`.
- Không tự đổi quyết định đã chốt, hợp đồng API, chỉ tiêu Q1–Q10 hay ngưỡng mức bảo vệ. Cần đổi thì đề xuất và chờ duyệt; khi được duyệt, cập nhật SPEC và DECISIONS cùng lúc, xuất lại `contracts/openapi.json` rồi sinh lại `frontend/lib/types.ts` (không sửa tay; xem SPEC §8).
- Viết test cùng code. Unit và integration test không gọi LLM thật (mock `llm/client.py`); test cần LLM thật đánh dấu `@pytest.mark.llm`.
- Kết thúc phase: chạy toàn bộ test, báo cáo từng mục trong cổng chất lượng của phase: đạt / chưa đạt / lý do.
- Dùng thư viện mã nguồn mở nào thì ghi tên và giấy phép để đưa vào README.

## Lệnh
```bash
# Backend
cd backend
uv sync
uv run alembic upgrade head
uv run python -m app.seed
uv run uvicorn app.main:app --reload
uv run pytest -m "not llm"
uv run ruff check . && uv run black --check .
uv run python -m app.export_openapi   # ghi ../contracts/openapi.json (commit file này)

# Frontend
cd frontend
pnpm install
pnpm dev
pnpm gen:types        # sinh lib/types.ts từ ../contracts/openapi.json, không cần backend chạy
pnpm lint && pnpm build

# Eval và kịch bản (chạy từ gốc repo; gọi LLM thật, tốn chi phí)
uv run --project backend python evals/run_eval.py --level balanced
uv run --project backend python evals/run_scenarios.py --runs 5
```

## Ràng buộc cuộc thi
- Hạn nộp: 23:59:59 ngày 03/12/2026 (GMT+7); đội nộp trước 20:00. Sau hạn **không sửa code, không cập nhật sản phẩm đang chạy**.
- Sản phẩm phải chạy ổn định đến hết 11/12/2026, giám khảo tự dùng được không cần đăng nhập.
- README phải khai báo: cách chạy, công nghệ, Tài sản có sẵn, thư viện mã nguồn mở, công cụ AI đã dùng (OpenAI, Claude Code).
- Mọi code phải viết trong thời gian cuộc thi.
