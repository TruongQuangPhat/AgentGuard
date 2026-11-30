import type { Metadata } from "next";
import { Be_Vietnam_Pro, Geist_Mono } from "next/font/google";

import { AppSidebar } from "@/components/app-sidebar";
import { SessionProvider } from "@/components/session-provider";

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
      <body className="flex min-h-full flex-col text-foreground lg:flex-row">
        <SessionProvider>
          <AppSidebar />
          <div className="flex min-w-0 flex-1 flex-col">{children}</div>
        </SessionProvider>
      </body>
    </html>
  );
}
