import { render, screen } from "@testing-library/react";
import { CampaignCard } from "./campaign-card";
import { canCreate, cleanTag, validTag } from "./rules";
import { TrendRow } from "@/features/trending/trending-view";
import type { Schemas } from "@/lib/api";

const camp = (o: Partial<Schemas["CampaignOut"]> = {}): Schemas["CampaignOut"] => ({
  id: "c1", title: "Fix the Markacho road", description: "d", hashtag: "FixRoad", status: "active", goal_text: null,
  location: { id: "l1", level: "village", label: "Markacho, Koderma" },
  creator: { username: "asha", display_name: "Asha", verified: false },
  member_count: 1, post_count: 3, participant_count: 1, created_at: new Date().toISOString(), is_member: false, is_creator: false, ...o,
});

describe("campaign rules", () => {
  it("accepts the same hashtags as the API", () => {
    expect(validTag("#FixRoad")).toBe(true);
    for (const bad of ["x", "12345", "has space", "bad-dash", "a".repeat(51)]) expect(validTag(bad)).toBe(false);
    expect(cleanTag("  #Tag ")).toBe("Tag");
  });
  it("needs title, description, hashtag and an area", () => {
    const ok = { title: "Fix the road", description: "Details", hashtag: "FixRoad", locationId: "l1" };
    expect(canCreate(ok)).toBe(true);
    expect(canCreate({ ...ok, title: "Fix" })).toBe(false);
    expect(canCreate({ ...ok, locationId: undefined })).toBe(false);
  });
});

describe("campaign card", () => {
  it("links to the campaign and shows people, not likes", () => {
    const { container } = render(<ul><CampaignCard c={camp()} /></ul>);
    expect(screen.getByRole("link", { name: "Fix the Markacho road" })).toHaveAttribute("href", "/campaigns/c1");
    expect(screen.getByText(/1 person has posted/)).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/likes?\b/i);
  });
});

describe("campaign trending row", () => {
  it("links to the campaign page", () => {
    const item: Schemas["TrendItem"] = { rank: 1, subject_type: "campaign", score: 5, participants: 6, campaign_id: "c1", title: "Fix the Markacho road", hashtag: "FixRoad", area: "Koderma", breakdown: { growth: 1 } };
    render(<ol><TrendRow item={item} /></ol>);
    expect(screen.getByRole("link", { name: "Fix the Markacho road" })).toHaveAttribute("href", "/campaigns/c1");
    expect(screen.getByText("6 different people")).toBeInTheDocument();
  });
});
