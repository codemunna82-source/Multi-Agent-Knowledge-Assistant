export const TAG_RE = /^[\w\u0900-\u097F]{2,50}$/u;

/** Strips a leading # and checks the same rule the API enforces. */
export function cleanTag(raw: string): string {
  return raw.trim().replace(/^#/, "");
}

export function validTag(raw: string): boolean {
  const t = cleanTag(raw);
  return TAG_RE.test(t) && !/^\d+$/.test(t);
}

export function canCreate(f: { title: string; description: string; hashtag: string; locationId?: string }): boolean {
  return f.title.trim().length >= 5 && f.title.trim().length <= 200 && f.description.trim().length > 0 && validTag(f.hashtag) && Boolean(f.locationId);
}

export const STATUS_TEXT = { active: "Active", paused: "Paused", concluded: "Concluded", removed: "Removed" } as const;
