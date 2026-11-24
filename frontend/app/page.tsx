import { StartRunCard } from "@/components/run/start-run-card";
import { SessionSummary } from "@/components/session-summary";

export default function HomePage() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-8 px-4 py-10 sm:py-16">
      <section className="space-y-4">
        <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">
          AgentGuard: lớp kiểm soát thanh toán cho AI agent
        </h1>
        <p className="text-lg text-muted-foreground">
          AI agent sắp tự thanh toán thay bạn. Agent có thể bị chèn lệnh, bị dẫn tới shop giả hoặc
          tiêu vượt ủy quyền. AgentGuard kiểm tra từng lệnh thanh toán theo ủy quyền bạn đặt và trả
          lời <strong>Cho phép</strong>, <strong>Hỏi lại</strong> hoặc <strong>Chặn</strong>, kèm
          lời giải thích.
        </p>
      </section>
      <SessionSummary />
      <StartRunCard />
      <p className="text-sm text-muted-foreground">
        Mọi cửa hàng, sản phẩm và ví trong bản demo đều là dữ liệu giả lập. Không cần đăng nhập.
      </p>
    </main>
  );
}
