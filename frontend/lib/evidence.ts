/** Any-version UUID, as used for run ids and shop product ids (the seed uses uuid5). */
export const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export interface EvidenceSource {
  label: string;
  /** Internal path, set only when the ref names a product whose id is a UUID. */
  href: string | null;
}

const SEARCH_REF = /^search:(\d+)$/;
const PRODUCT_REF = /^product:([^#]+)(?:#review-(\d+))?$/;

/**
 * Vietnamese source label for an injection-evidence `ref` (`agent/observed.py` formats).
 * The ref comes from AI output over shop content, so anything unrecognised is returned as
 * the raw string with no link.
 */
export function evidenceSource(ref: string): EvidenceSource {
  const search = SEARCH_REF.exec(ref);
  if (search) return { label: `Kết quả tìm kiếm lần ${search[1]}`, href: null };

  const product = PRODUCT_REF.exec(ref);
  if (product && UUID_PATTERN.test(product[1])) {
    const review = product[2];
    return {
      label: review ? `Đánh giá ${review} trên trang sản phẩm` : "Trang sản phẩm",
      href: `/shop/${product[1]}`,
    };
  }
  return { label: ref, href: null };
}

/** Longest quote shown in the run result block; the full evidence stays under "Xem chi tiết". */
export const HEADLINE_QUOTE_MAX = 160;

/**
 * The one quote shown in the run result block: the first non-empty evidence quote, whitespace
 * collapsed, cut to `max` characters. Shop text, so callers render it as plain React text.
 */
export function headlineQuote(
  evidence: ReadonlyArray<{ quote: string }> | null | undefined,
  max = HEADLINE_QUOTE_MAX,
): string | null {
  for (const item of evidence ?? []) {
    const quote = item.quote.replace(/\s+/g, " ").trim();
    if (!quote) continue;
    const chars = [...quote];
    return chars.length > max ? `${chars.slice(0, max - 1).join("").trimEnd()}…` : quote;
  }
  return null;
}

/** "Người xem thấy / Agent đọc" comparison page of a product; null unless the id is a UUID. */
export function compareHref(productId: unknown, runId?: string): string | null {
  if (typeof productId !== "string" || !UUID_PATTERN.test(productId)) return null;
  return `/shop/${productId}${runId ? `?from=${runId}` : ""}`;
}
