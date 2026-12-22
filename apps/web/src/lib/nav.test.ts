import { isActive } from "@/components/layout/left-nav";
import { MOBILE_NAV_SLUGS, NAV_ITEMS, SECTION_SLUGS } from "./nav";

describe("navigation config", () => {
  it("has the ten sidebar entries from the product spec, in order", () => {
    expect(NAV_ITEMS.map((n) => n.label)).toEqual([
      "Home", "Explore", "India Trending", "My Location", "Issues", "Campaigns", "Representatives", "Notifications", "Messages", "Profile",
    ]);
  });
  it("has unique slugs and hrefs", () => {
    expect(new Set(NAV_ITEMS.map((n) => n.slug)).size).toBe(NAV_ITEMS.length);
    expect(new Set(NAV_ITEMS.map((n) => n.href)).size).toBe(NAV_ITEMS.length);
  });
  it("every mobile slug exists and every section route is generated", () => {
    for (const s of MOBILE_NAV_SLUGS) expect(NAV_ITEMS.some((n) => n.slug === s)).toBe(true);
    expect(SECTION_SLUGS).toContain("compose");
    expect(SECTION_SLUGS).not.toContain("home");
  });
  it("matches active routes by segment, not by prefix text", () => {
    expect(isActive("/", "/")).toBe(true);
    expect(isActive("/issues/123", "/issues")).toBe(true);
    expect(isActive("/issues-archive", "/issues")).toBe(false);
    expect(isActive("/issues", "/")).toBe(false);
  });
});
