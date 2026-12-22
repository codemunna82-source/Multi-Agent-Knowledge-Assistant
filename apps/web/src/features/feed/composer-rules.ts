export const POST_MAX = 1000;
export const MAX_IMAGES = 4;

export const charCount = (s: string) => Array.from(s).length;

export function canSubmit(body: string, uploading: boolean, busy: boolean): boolean {
  const n = charCount(body.trim());
  return n > 0 && n <= POST_MAX && !uploading && !busy;
}

/** Users may only label their own posts as opinion or allegation. "Verified fact" is awarded by the platform. */
export const CLAIM_CHOICES = [
  { value: "opinion", label: "Opinion", hint: "Your view on the matter." },
  { value: "user_allegation", label: "Allegation", hint: "Something you say happened. It is shown as unverified." },
] as const;
