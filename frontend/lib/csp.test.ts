import { describe, expect, it } from "vitest";

import { buildCsp } from "@/lib/csp";

function directives(policy: string): Map<string, string> {
  return new Map(
    policy.split(";").map((part) => {
      const [name, ...values] = part.trim().split(/\s+/);
      return [name, values.join(" ")];
    }),
  );
}

describe("buildCsp", () => {
  it("builds the production policy with the API origin", () => {
    const policy = directives(buildCsp({ apiBase: "https://api.example/", dev: false }));

    expect(policy.get("connect-src")).toBe("'self' https://api.example");
    expect(policy.get("default-src")).toBe("'self'");
    expect(policy.get("object-src")).toBe("'none'");
    expect(policy.get("frame-ancestors")).toBe("'none'");
    expect(policy.get("base-uri")).toBe("'self'");
    expect(policy.get("form-action")).toBe("'self'");
    expect(policy.get("img-src")).toBe("'self' data:");
    expect(policy.get("script-src")).toBe("'self' 'unsafe-inline'");
    expect(policy.get("style-src")).toBe("'self' 'unsafe-inline'");
    expect(policy.get("font-src")).toBe("'self'");
    expect(buildCsp({ apiBase: "https://api.example/", dev: false })).not.toContain(
      "'unsafe-eval'",
    );
  });

  it("allows eval and websockets only in development", () => {
    const policy = directives(buildCsp({ apiBase: "http://localhost:8000", dev: true }));

    expect(policy.get("script-src")).toBe("'self' 'unsafe-inline' 'unsafe-eval'");
    expect(policy.get("connect-src")).toBe("'self' http://localhost:8000 ws:");
  });

  it("falls back to 'self' when the API base is empty, missing or invalid", () => {
    for (const apiBase of ["", undefined, "not a url"]) {
      const policy = directives(buildCsp({ apiBase, dev: false }));
      expect(policy.get("connect-src")).toBe("'self'");
    }
  });
});
