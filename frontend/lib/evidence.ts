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
