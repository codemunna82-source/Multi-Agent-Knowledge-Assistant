import { render, screen } from "@testing-library/react";
import { Breakdown, TrendRow } from "./trending-view";
import type { Schemas } from "@/lib/api";

const item = (o: Partial<Schemas["TrendItem"]> = {}): Schemas["TrendItem"] => ({
  rank: 1, subject_type: "issue", score: 9.1, participants: 7, post_id: "p1", area: "Markacho, Koderma, Jharkhand",
  issue: { title: "Road broken near school", category: "roads", status: "newly_reported", status_changed_at: new Date().toISOString() },
  breakdown: { effective_participants: 6, growth: 2, recency: 0.9, diversity: 1, evidence: 1, burst: 1, cluster: 1 }, ...o,
});

describe("trending rows", () => {
  it("shows distinct people and never a like count", () => {
    const { container } = render(<ol><TrendRow item={item()} /></ol>);
    expect(screen.getByText("7 different people")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/likes?\b/i);
    expect(screen.getByRole("link", { name: "Road broken near school" })).toHaveAttribute("href", "/issues/p1");
  });
  it("renders hashtags without a link and keeps singular wording", () => {
    render(<ol><TrendRow item={item({ subject_type: "hashtag", hashtag: "FixRoads", issue: null, post_id: null, participants: 1 })} /></ol>);
    expect(screen.getByText("#FixRoads")).toBeInTheDocument();
    expect(screen.getByText("1 different person")).toBeInTheDocument();
  });
  it("explains every factor with a readable label", () => {
    render(<Breakdown breakdown={{ growth: 2, burst: 0.4 }} />);
    expect(screen.getByText("Growth")).toBeInTheDocument();
    expect(screen.getByText("Burst check")).toBeInTheDocument();
  });
});
