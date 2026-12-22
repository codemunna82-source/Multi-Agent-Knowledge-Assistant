import { render, screen } from "@testing-library/react";
import { PostCard, type Post } from "@/components/feed/post-card";
import { CATEGORIES, STATUS_LABEL, validTitle } from "@/lib/issues";
import { Timeline } from "./timeline";

const issuePost = (): Post => ({
  id: "i1", author: { username: "asha", display_name: "Asha", avatar_url: null, verified: false }, body: "Potholes everywhere", language: "en",
  visibility: "public", claim_type: "user_allegation", kind: "issue", location: null, media: [], hashtags: [], mentions: [], counts: {} as Post["counts"],
  created_at: new Date().toISOString(), is_mine: false, viewer: { liked: false, reposted: false, bookmarked: false },
  issue: { title: "Road broken near school", category: "roads", status: "submitted_to_authority", status_changed_at: new Date().toISOString() },
});

describe("issues UI", () => {
  it("shows an issue card with title, category, status and the claim label", () => {
    render(<PostCard post={issuePost()} />);
    expect(screen.getByRole("link", { name: "Road broken near school" })).toHaveAttribute("href", "/issues/i1");
    expect(screen.getByText("Roads")).toBeInTheDocument();
    expect(screen.getByText("Submitted to authority")).toBeInTheDocument();
    expect(screen.getByText("User allegation")).toBeInTheDocument();
  });
  it("covers every API category and status with a label", () => {
    expect(CATEGORIES).toHaveLength(17);
    expect(Object.keys(STATUS_LABEL)).toHaveLength(7);
  });
  it("validates titles like the server", () => {
    expect(validTitle("abc")).toBe(false);
    expect(validTitle("  Broken   road ")).toBe(true);
    expect(validTitle("x".repeat(201))).toBe(false);
  });
  it("renders timeline entries as text, flags reviewers, and ignores unsafe photo URLs", () => {
    const { container } = render(
      <Timeline updates={[{
        id: "u1", author: { username: "mod", display_name: "Mod", avatar_url: null, verified: false }, body: "<b>checked</b>", new_status: "acknowledged",
        claim_type: "verified_fact", is_official_response: false, by_reviewer: true, created_at: new Date().toISOString(),
        media: [{ id: "m", kind: "image", url: "javascript:alert(1)" }],
      }]} />,
    );
    expect(screen.getByText("Reviewer")).toBeInTheDocument();
    expect(screen.getByText("Verified fact")).toBeInTheDocument();
    expect(container.querySelector("b")).toBeNull();
    expect(container.querySelector("img[alt^='Photo']")).toBeNull();
  });
});
