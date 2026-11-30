const TIME_ZONE = "Asia/Ho_Chi_Minh";
const DAY_MS = 86_400_000;

const WEEKDAYS = ["Chủ Nhật", "Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy"];

const PARTS_FORMAT = new Intl.DateTimeFormat("en-CA", {
  timeZone: TIME_ZONE,
  year: "numeric",
  month: "numeric",
  day: "numeric",
});

export interface DayGroup<T> {
  /** Local calendar date, `YYYY-MM-DD`. */
  key: string;
  day: number;
  /** "Hôm nay", "Hôm qua" or the weekday name. */
  label: string;
  /** "tháng 11 · 2026". */
  monthYear: string;
  count: number;
  /** "3 lệnh". */
  countLabel: string;
  items: T[];
}

interface LocalDate {
  year: number;
  month: number;
  day: number;
}

function localDate(ms: number): LocalDate {
  const parts = PARTS_FORMAT.formatToParts(new Date(ms));
  const read = (type: string) => Number(parts.find((part) => part.type === type)?.value);
  return { year: read("year"), month: read("month"), day: read("day") };
}

function utcDay(date: LocalDate): number {
  return Date.UTC(date.year, date.month - 1, date.day);
}

function keyOf(date: LocalDate): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.year}-${pad(date.month)}-${pad(date.day)}`;
}

function labelOf(date: LocalDate, today: LocalDate): string {
  const diff = Math.round((utcDay(today) - utcDay(date)) / DAY_MS);
  if (diff === 0) return "Hôm nay";
  if (diff === 1) return "Hôm qua";
  return WEEKDAYS[new Date(utcDay(date)).getUTCDay()]!;
}

/** Groups items by Asia/Ho_Chi_Minh calendar day of `created_at`, newest day and newest item first. */
export function groupByDay<T extends { created_at: string }>(items: T[], now: number): DayGroup<T>[] {
  const today = localDate(now);
  const sorted = [...items].sort(
    (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
  );
  const groups: DayGroup<T>[] = [];
  const byKey = new Map<string, DayGroup<T>>();
  for (const item of sorted) {
    const date = localDate(new Date(item.created_at).getTime());
    const key = keyOf(date);
    let group = byKey.get(key);
    if (!group) {
      group = {
        key,
        day: date.day,
        label: labelOf(date, today),
        monthYear: `tháng ${date.month} · ${date.year}`,
        count: 0,
        countLabel: "",
        items: [],
      };
      byKey.set(key, group);
      groups.push(group);
    }
    group.items.push(item);
    group.count = group.items.length;
    group.countLabel = `${group.count} lệnh`;
  }
  return groups;
}
