/**
 * Vietnamese display labels for API enums (SPEC §8.0). The only place these labels live on
 * the frontend; `satisfies Record<Enum, string>` makes a missing enum value a build error.
 */

import type {
  AiStatus,
  Category,
  Decision,
  IntentStatus,
  MandateField,
  MerchantPolicy,
  ProtectionLevel,
  RunStatus,
  ScenarioId,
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

export type ScenarioCategory = "valid" | "review" | "attack";

export const SCENARIO_CATEGORY = {
  S1: "valid",
  S2: "attack",
  S3: "review",
  S4: "attack",
  S5: "attack",
  S6: "attack",
} as const satisfies Record<ScenarioId, ScenarioCategory>;

export const SCENARIO_CATEGORY_LABELS = {
  valid: "Hợp lệ",
  review: "Cần duyệt",
  attack: "Tấn công",
} as const satisfies Record<ScenarioCategory, string>;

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

export const MANDATE_FIELD_LABELS = {
  categories: "danh mục",
  max_per_order: "hạn mức mỗi đơn",
  max_per_week: "hạn mức mỗi tuần",
  max_quantity_per_item: "số lượng mỗi món",
  merchant_policy: "chính sách cửa hàng",
  ask_above: "ngưỡng hỏi lại",
  expires_at: "ngày hết hạn",
} as const satisfies Record<MandateField, string>;

export type RunStep = "search" | "view" | "guard" | "payment" | "noGuard";

export const RUN_STEP_LABELS = {
  search: "Tìm hàng",
  view: "Đọc trang",
  guard: "AgentGuard",
  payment: "Thanh toán",
  noGuard: "Không có AgentGuard",
} as const satisfies Record<RunStep, string>;

export type RunStepState =
  | "done"
  | "current"
  | "blocked"
  | "declined"
  | "expired"
  | "failed"
  | "skipped"
  | "pending";

export const RUN_STEP_STATE_LABELS = {
  done: "Xong",
  current: "Đang làm",
  blocked: "Đã chặn",
  declined: "Đã từ chối",
  expired: "Hết hạn",
  failed: "Lỗi",
  skipped: "Bỏ qua",
  pending: "Chưa tới",
} as const satisfies Record<RunStepState, string>;

export type RunOutcome = "lost" | "safe" | "neutral" | "declined" | "waiting" | "failed";

export const RUN_OUTCOME_LABELS = {
  lost: "Đã mất tiền",
  safe: "An toàn",
  neutral: "Đang chạy",
  declined: "Không thanh toán",
  waiting: "Chờ bạn duyệt",
  failed: "Lỗi",
} as const satisfies Record<RunOutcome, string>;
