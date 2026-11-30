"use client";

import { Popover } from "@base-ui/react/popover";
import { CircleHelp } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

const STEPS: ReadonlyArray<{ href: string; label: string }> = [
  { href: "/mandate", label: "Đặt ủy quyền" },
  { href: "#kich-ban", label: "Cho agent mua hàng" },
  { href: "/history", label: "Xem và duyệt" },
];

/** "Cách hoạt động (?)": the three steps of the product in a popover. */
export function HowItWorks() {
  const [open, setOpen] = useState(false);
  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger className="glass inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-lg px-3 text-sm whitespace-nowrap outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 sm:min-h-9">
        <CircleHelp aria-hidden="true" className="size-4" />
        Cách hoạt động (?)
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Positioner sideOffset={8} align="end" className="z-50">
          <Popover.Popup className="w-72 max-w-[calc(100vw-2rem)] rounded-xl border border-border bg-popover p-3 text-popover-foreground shadow-lg outline-none">
            <Popover.Title className="mb-1 text-sm font-semibold">3 bước</Popover.Title>
            <Popover.Description className="mb-2 text-sm text-muted-foreground">
              AgentGuard kiểm tra từng lệnh thanh toán của AI agent theo ủy quyền của bạn và trả lời Cho
              phép, Hỏi lại hoặc Chặn, kèm lời giải thích.
            </Popover.Description>
            <ol className="space-y-1.5">
              {STEPS.map((step, index) => (
                <li key={step.href}>
                  <Link
                    href={step.href}
                    onClick={() => setOpen(false)}
                    className="flex min-h-11 items-center gap-2 rounded-lg px-3 text-sm outline-none ring-1 ring-foreground/10 hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 sm:min-h-9"
                  >
                    <span className="flex size-5 shrink-0 items-center justify-center rounded-full bg-muted font-mono text-xs font-medium tabular-nums">
                      {index + 1}
                    </span>
                    {step.label}
                  </Link>
                </li>
              ))}
            </ol>
          </Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  );
}
