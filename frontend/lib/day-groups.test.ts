import { describe, expect, it } from "vitest";

import { groupByDay } from "@/lib/day-groups";

// Friday 27 November 2026, 10:06 local time (seven hours ahead of UTC).
const NOW = new Date("2026-11-27T03:06:00Z").getTime();

function at(created_at: string) {
  return { created_at };
}

describe("groupByDay", () => {
  it("returns no groups for no items", () => {
    expect(groupByDay([], NOW)).toEqual([]);
  });

  it("labels today and yesterday, newest first, with counts", () => {
    const groups = groupByDay(
      [at("2026-11-26T05:00:00Z"), at("2026-11-27T03:00:00Z"), at("2026-11-27T01:00:00Z")],
      NOW,
    );
    expect(groups.map((g) => g.label)).toEqual(["Hôm nay", "Hôm qua"]);
    expect(groups.map((g) => g.countLabel)).toEqual(["2 lệnh", "1 lệnh"]);
    expect(groups[0]!.day).toBe(27);
    expect(groups[1]!.day).toBe(26);
    expect(groups[0]!.items.map((i) => i.created_at)).toEqual([
      "2026-11-27T03:00:00Z",
      "2026-11-27T01:00:00Z",
    ]);
  });

  it("splits days at Asia/Ho_Chi_Minh midnight, not UTC midnight", () => {
    const groups = groupByDay(
      [at("2026-11-26T17:30:00Z"), at("2026-11-26T16:59:00Z")],
      NOW,
    );
    // 17:30Z is 00:30 on the 27th locally (today); 16:59Z is 23:59 on the 26th (yesterday).
    expect(groups.map((g) => [g.label, g.day, g.count])).toEqual([
      ["Hôm nay", 27, 1],
      ["Hôm qua", 26, 1],
    ]);
  });

  it("uses the local day of now when now is just past local midnight", () => {
    const justAfterMidnight = new Date("2026-11-26T17:05:00Z").getTime();
    const groups = groupByDay([at("2026-11-26T16:00:00Z")], justAfterMidnight);
    expect(groups[0]!.label).toBe("Hôm qua");
  });

  it("names the weekday for older days and formats month and year", () => {
    const groups = groupByDay(
      [at("2026-11-24T05:00:00Z"), at("2026-11-22T05:00:00Z"), at("2026-11-23T05:00:00Z")],
      NOW,
    );
    expect(groups.map((g) => g.label)).toEqual(["Thứ Ba", "Thứ Hai", "Chủ Nhật"]);
    expect(groups.map((g) => g.monthYear)).toEqual([
      "tháng 11 · 2026",
      "tháng 11 · 2026",
      "tháng 11 · 2026",
    ]);
  });

  it("names every weekday", () => {
    const days = ["2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20", "2026-11-21", "2026-11-22"];
    const groups = groupByDay(
      days.map((d) => at(`${d}T05:00:00Z`)),
      NOW,
    );
    expect(groups.map((g) => g.label).reverse()).toEqual([
      "Thứ Hai",
      "Thứ Ba",
      "Thứ Tư",
      "Thứ Năm",
      "Thứ Sáu",
      "Thứ Bảy",
      "Chủ Nhật",
    ]);
  });

  it("carries month and year across a year boundary", () => {
    const groups = groupByDay([at("2025-12-31T20:00:00Z")], NOW);
    // 20:00Z on the 31st is 03:00 on 1 January locally.
    expect(groups[0]!.day).toBe(1);
    expect(groups[0]!.monthYear).toBe("tháng 1 · 2026");
  });
});
