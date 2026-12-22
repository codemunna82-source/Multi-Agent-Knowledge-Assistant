const INTENT_HOSTS = new Set(["twitter.com", "www.facebook.com"]);

/** Only ever open share links that point at the platform we expect. */
export function safeIntentUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const u = new URL(url);
    return u.protocol === "https:" && INTENT_HOSTS.has(u.hostname) ? u.toString() : null;
  } catch {
    return null;
  }
}

export const PLATFORM_LABEL = { x: "X", facebook: "Facebook", instagram: "Instagram" } as const;
export type Platform = keyof typeof PLATFORM_LABEL;

export const STATE_LABEL: Record<string, string> = {
  awaiting_confirmation: "Waiting for your confirmation",
  queued: "Sending…",
  published: "Posted",
  failed: "X did not accept the post. Nothing was posted.",
  cancelled: "Cancelled",
  unsupported: "Share it yourself with the link below",
};
