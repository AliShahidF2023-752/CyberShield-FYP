/**
 * Domain hashing (spec rule 7).
 *
 * The extension computes domain_hash = SHA-256(salt + registrable domain)
 * CLIENT-SIDE. The salt is distributed at enrolment. Only the hash ever
 * leaves the browser — never URLs, paths, or query strings.
 */

/** Extract a rough registrable domain from a URL (last 2 labels). */
export function registrableDomain(url: string): string {
  try {
    const host = new URL(url).hostname.toLowerCase();
    const parts = host.split(".");
    if (parts.length >= 2) {
      return parts.slice(-2).join(".");
    }
    return host;
  } catch {
    return "";
  }
}

/** SHA-256 hex digest of a string (Web Crypto API). */
export async function sha256Hex(input: string): Promise<string> {
  const data = new TextEncoder().encode(input);
  const hashBuffer = await crypto.subtle.digest("SHA-256", data);
  const hashArray = Array.from(new Uint8Array(hashBuffer));
  return hashArray.map((b) => b.toString(16).padStart(2, "0")).join("");
}

/**
 * Compute the salted domain hash.
 * domain_hash = SHA-256(salt + registrableDomain(url))
 */
export async function computeDomainHash(salt: string, url: string): Promise<string> {
  const domain = registrableDomain(url);
  if (!domain) {
    throw new Error("Could not extract domain from URL");
  }
  return sha256Hex(`${salt}${domain}`);
}
