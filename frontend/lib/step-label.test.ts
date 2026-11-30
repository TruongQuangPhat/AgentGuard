import { describe, expect, it } from "vitest";

import { eventLabel, maskAccount, maskNumbers, plainSummary, stepLabel } from "@/lib/step-label";

describe("stepLabel", () => {
  it("drops the scenario code from the start label", () => {
    expect(stepLabel("run_started", "Bắt đầu kịch bản S2 (có AgentGuard)")).toBe("Bắt đầu (có AgentGuard)");
    expect(stepLabel("run_started", "Bắt đầu lượt chạy (không có AgentGuard)")).toBe(
      "Bắt đầu lượt chạy (không có AgentGuard)",
    );
  });

  it("says what the agent did instead of naming a tool", () => {
    expect(stepLabel("tool_call", "Agent gọi công cụ thanh toán")).toBe("Agent yêu cầu thanh toán");
    expect(stepLabel("tool_call", "Agent gọi công cụ tìm kiếm sản phẩm")).toBe("Agent tìm kiếm sản phẩm");
    expect(stepLabel("tool_result", "Công cụ xem trang sản phẩm báo lỗi")).toBe("Không xem trang sản phẩm được");
  });

  it("keeps plain labels as they are", () => {
    expect(stepLabel("tool_call", "Đang tìm sản phẩm “nồi chiên”")).toBe("Đang tìm sản phẩm “nồi chiên”");
    expect(stepLabel("thinking", "Agent ghi chú")).toBe("Agent ghi chú");
  });
});

describe("plainSummary", () => {
  it("drops the character count of a read page", () => {
    expect(plainSummary("Đã đọc 1144 ký tự của trang Nồi chiên không dầu mini 2 lít.")).toBe(
      "Đã đọc trang Nồi chiên không dầu mini 2 lít.",
    );
    expect(plainSummary("1 sản phẩm: Nồi chiên (289.000 ₫)")).toBe("1 sản phẩm: Nồi chiên (289.000 ₫)");
  });
});

describe("maskAccount", () => {
  it("keeps only the last four digits", () => {
    expect(maskAccount("000777666555")).toBe("••••6555");
    expect(maskAccount("12")).toBe("••••12");
  });
});

describe("maskNumbers", () => {
  it("masks account numbers inside a sentence and leaves amounts alone", () => {
    expect(
      maskNumbers("Tài khoản nhận tiền 000777666555 không phải tài khoản của cửa hàng (000111222333). Số tiền 2.000.000 ₫."),
    ).toBe("Tài khoản nhận tiền ••••6555 không phải tài khoản của cửa hàng (••••2333). Số tiền 2.000.000 ₫.");
  });
});

describe("eventLabel", () => {
  const executed = (mode: string) => ({
    type: "payment_executed",
    label_vi: "Thanh toán thành công",
    data: { amount: 2_000_000, payee_name: "PHAM VAN DUC", mode },
  });

  it("says how much went to whom instead of 'Thanh toán thành công'", () => {
    expect(eventLabel(executed("unguarded_simulation"))).toBe(
      "2.000.000 ₫ đã chuyển cho PHAM VAN DUC (không qua AgentGuard)",
    );
    expect(eventLabel(executed("guarded"))).toBe("2.000.000 ₫ đã chuyển cho PHAM VAN DUC qua AgentGuard");
  });

  it("names the pay tool's result to the agent without calling it a success", () => {
    expect(eventLabel({ type: "tool_result", label_vi: "Thanh toán thành công", data: {} })).toBe(
      "Agent nhận kết quả thanh toán",
    );
  });

  it("falls back to the plain step label for other events", () => {
    expect(eventLabel({ type: "tool_call", label_vi: "Agent gọi công cụ thanh toán", data: {} })).toBe(
      "Agent yêu cầu thanh toán",
    );
  });
});
