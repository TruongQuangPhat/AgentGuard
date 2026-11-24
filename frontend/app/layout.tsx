import type { Metadata } from "next";
import { Be_Vietnam_Pro, Geist_Mono } from "next/font/google";
import { ShieldCheck } from "lucide-react";

import "./globals.css";

const sans = Be_Vietnam_Pro({
  variable: "--font-sans",
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600", "700"],
});

const mono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "AgentGuard",
  description:
    "AgentGuard kiểm tra từng lệnh thanh toán của AI agent theo ủy quyền của bạn: cho phép, hỏi lại hoặc chặn.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="vi" className={`${sans.variable} ${mono.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col bg-background text-foreground">
        <header className="border-b">
          <div className="mx-auto flex w-full max-w-3xl items-center gap-2 px-4 py-3">
            <ShieldCheck aria-hidden="true" className="size-5" />
            <span className="font-semibold">AgentGuard</span>
            <span className="text-sm text-muted-foreground">Bản demo</span>
          </div>
        </header>
        {children}
      </body>
    </html>
  );
}
