/**
 * Hash determinism + salt sensitivity tests (M13).
 */

import { describe, it, expect } from "vitest";
import { registrableDomain } from "../hash";

describe("registrableDomain", () => {
  it("extracts last two labels", () => {
    expect(registrableDomain("http://sub.example.com/path")).toBe("example.com");
    expect(registrableDomain("https://example.com/")).toBe("example.com");
  });

  it("handles malformed URLs", () => {
    expect(registrableDomain("not a url")).toBe("");
  });

  it("lowercases", () => {
    expect(registrableDomain("HTTP://EXAMPLE.COM/")).toBe("example.com");
  });
});

describe("sha256Hex + computeDomainHash", () => {
  // Node 18+ has globalThis.crypto with subtle
  it("is deterministic", async () => {
    const { computeDomainHash } = await import("../hash");
    const h1 = await computeDomainHash("salt123", "http://example.com/x");
    const h2 = await computeDomainHash("salt123", "http://example.com/y");
    // Same domain, different path → same hash (path irrelevant)
    expect(h1).toBe(h2);
  });

  it("is salt-sensitive", async () => {
    const { computeDomainHash } = await import("../hash");
    const h1 = await computeDomainHash("salt_a", "http://example.com/");
    const h2 = await computeDomainHash("salt_b", "http://example.com/");
    expect(h1).not.toBe(h2);
  });

  it("produces 64-char hex", async () => {
    const { computeDomainHash } = await import("../hash");
    const h = await computeDomainHash("salt", "http://example.com/");
    expect(h).toMatch(/^[0-9a-f]{64}$/);
  });

  it("ignores path and query (privacy)", async () => {
    const { computeDomainHash } = await import("../hash");
    const h1 = await computeDomainHash("salt", "http://example.com/secret?token=***");
    const h2 = await computeDomainHash("salt", "http://example.com/other");
    expect(h1).toBe(h2); // Same domain → same hash regardless of path/query
  });
});
