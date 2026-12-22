import { CLAIM_CHOICES, POST_MAX, canSubmit, charCount } from "./composer-rules";
import { checkImage } from "@/lib/upload";
import { relativeTime } from "@/lib/time";

describe("composer rules", () => {
  it("counts characters the way people see them, not UTF-16 units", () => {
    expect(charCount("😀😀")).toBe(2);
    expect(charCount("मरकच्चो")).toBeGreaterThan(0);
  });
  it("blocks empty, over-long, uploading and in-flight submits", () => {
    expect(canSubmit("   ", false, false)).toBe(false);
    expect(canSubmit("a".repeat(POST_MAX + 1), false, false)).toBe(false);
    expect(canSubmit("a".repeat(POST_MAX), false, false)).toBe(true);
    expect(canSubmit("ok", true, false)).toBe(false);
    expect(canSubmit("ok", false, true)).toBe(false);
  });
  it("never offers Verified fact as a user choice", () => {
    expect(CLAIM_CHOICES.map((c) => c.value)).toEqual(["opinion", "user_allegation"]);
  });
  it("validates images before uploading", () => {
    expect(checkImage({ type: "image/svg+xml", size: 10 })).toMatch(/JPEG/);
    expect(checkImage({ type: "image/jpeg", size: 11 * 1024 * 1024 })).toMatch(/10 MB/);
    expect(checkImage({ type: "image/png", size: 1000 })).toBeNull();
  });
  it("formats relative times", () => {
    const now = new Date("2026-12-19T10:00:00Z");
    expect(relativeTime("2026-12-19T09:59:50Z", now)).toBe("just now");
    expect(relativeTime("2026-12-19T09:00:00Z", now)).toBe("1 hour ago");
    expect(relativeTime("2026-12-17T10:00:00Z", now)).toBe("2 days ago");
  });
});
