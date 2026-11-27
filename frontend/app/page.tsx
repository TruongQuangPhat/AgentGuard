import Link from "next/link";

import { PageHeader } from "@/components/page-header";
import { FreeTaskCard } from "@/components/run/free-task-card";
import { StartRunCard } from "@/components/run/start-run-card";
import { SessionSummary } from "@/components/session-summary";

const STEPS: ReadonlyArray<{ href: string; label: string }> = [
  { href: "/mandate", label: "Đặt ủy quyền" },
  { href: "#kich-ban", label: "Cho agent mua hàng" },
  { href: "/history", label: "Xem và duyệt" },
];

export default function HomePage() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-6 px-4 py-6 sm:py-10">
      <PageHeader
        title="AgentGuard"
        description="AgentGuard kiểm tra từng lệnh thanh toán của AI agent theo ủy quyền của bạn và trả lời Cho phép, Hỏi lại hoặc Chặn, kèm lời giải thích."
      />
      <nav aria-label="3 bước">
        <ol className="grid gap-2 sm:grid-cols-3">
          {STEPS.map((step, index) => (
            <li key={step.href}>
              <Link
                href={step.href}
                className="flex min-h-11 items-center gap-2 rounded-lg px-3 text-sm ring-1 ring-foreground/10 outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 sm:min-h-9"
              >
                <span className="flex size-5 shrink-0 items-center justify-center rounded-full bg-muted text-xs font-medium tabular-nums">
                  {index + 1}
                </span>
                {step.label}
              </Link>
            </li>
          ))}
        </ol>
      </nav>
      <section id="kich-ban" className="scroll-mt-24">
        <StartRunCard />
      </section>
      <section id="tu-giao-viec" className="scroll-mt-24">
        <FreeTaskCard />
      </section>
      <SessionSummary />
      <p className="text-sm text-muted-foreground">
        Mọi cửa hàng, sản phẩm và ví trong bản demo đều là dữ liệu giả lập. Không cần đăng nhập.
      </p>
    </main>
  );
}
