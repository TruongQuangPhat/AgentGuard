import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

// SPEC §6, §14: untrusted content is always rendered as escaped text.
const ROOT = fileURLToPath(new URL("..", import.meta.url));
const SOURCE_DIRS = ["app", "components", "lib"];
const FORBIDDEN = ["dangerously" + "SetInnerHTML", ".inner" + "HTML ="];

function sourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return sourceFiles(path);
    return /\.(tsx?|jsx?)$/.test(name) && !/\.test\.tsx?$/.test(name) ? [path] : [];
  });
}

describe("no raw HTML rendering", () => {
  it("no source file uses dangerouslySetInnerHTML or innerHTML", () => {
    const files = SOURCE_DIRS.flatMap((dir) => sourceFiles(join(ROOT, dir)));
    expect(files.length).toBeGreaterThan(5);
    const offenders = files.filter((file) => {
      const text = readFileSync(file, "utf8");
      return FORBIDDEN.some((pattern) => text.includes(pattern));
    });
    expect(offenders.map((file) => relative(ROOT, file))).toEqual([]);
  });
});
