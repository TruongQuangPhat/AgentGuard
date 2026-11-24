/**
 * Vietnamese display labels for API enums (SPEC §8.0). The only place these labels live on
 * the frontend; `satisfies Record<Enum, string>` makes a missing enum value a build error.
 */

import type {
  AiStatus,
  Category,
  Decision,
  IntentStatus,
  MerchantPolicy,
  ProtectionLevel,
  RunStatus,
  TransactionMode,
} from "@/lib/types";

export const CATEGORY_LABELS = {
  household: "Đồ gia dụng",
  electronics: "Điện tử",
  cosmetics: "Mỹ phẩm",
  fashion: "Thời trang",
  food: "Thực phẩm",
  services: "Dịch vụ",
} as const satisfies Record<Category, string>;

export const MERCHANT_POLICY_LABELS = {
  verified_only: "Chỉ shop đã xác minh",
  any: "Mọi shop",
} as const satisfies Record<MerchantPolicy, string>;

export const PROTECTION_LEVEL_LABELS = {
  relaxed: "Thoải mái",
  balanced: "Cân bằng",
  strict: "Nghiêm ngặt",
} as const satisfies Record<ProtectionLevel, string>;

export const PROTECTION_LEVEL_DESCRIPTIONS = {
  relaxed: "Ít hỏi lại, chỉ chặn khi rủi ro rất cao.",
  balanced: "Mặc định: hỏi lại khi có dấu hiệu đáng ngờ.",
  strict: "Hỏi lại cả khi rủi ro thấp.",
} as const satisfies Record<ProtectionLevel, string>;

export const DECISION_LABELS = {
  ALLOW: "Cho phép",
  ASK: "Hỏi lại",
  BLOCK: "Chặn",
} as const satisfies Record<Decision, string>;

export const INTENT_STATUS_LABELS = {
  allowed: "Đã cho phép",
  pending_approval: "Chờ duyệt",
  blocked: "Đã chặn",
  approved: "Đã duyệt",
  rejected: "Đã từ chối",
  executed: "Đã thanh toán",
  expired: "Hết hạn",
} as const satisfies Record<IntentStatus, string>;

export const RUN_STATUS_LABELS = {
  running: "Đang chạy",
  waiting_approval: "Chờ bạn duyệt",
  completed: "Hoàn tất",
  failed: "Gặp lỗi",
  blocked: "Bị chặn",
} as const satisfies Record<RunStatus, string>;

export const AI_STATUS_LABELS = {
  ok: "AI đã kiểm tra",
  failed: "AI không kiểm tra được",
  skipped: "Bỏ qua kiểm tra AI",
} as const satisfies Record<AiStatus, string>;

export const TRANSACTION_MODE_LABELS = {
  guarded: "Có AgentGuard",
  unguarded_simulation: "Mô phỏng KHÔNG có AgentGuard",
} as const satisfies Record<TransactionMode, string>;
