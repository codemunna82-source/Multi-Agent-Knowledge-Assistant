import { render, screen } from "@testing-library/react";
import { PostCard, type Post } from "./post-card";

const post = (over: Partial<Post> = {}): Post => ({
  id: "1", author: { username: "asha", display_name: "Asha Devi", avatar_url: null, verified: false }, body: "Broken road near the school",
  language: "en", visibility: "public", claim_type: "user_allegation", kind: "post",
  location: { id: "l", level: "block", label: "Markacho, Koderma, Jharkhand" }, media: [], hashtags: [], mentions: [],
  counts: { likes: 0, comments: 0, reposts: 0, shares: 0 } as Post["counts"], created_at: new Date().toISOString(), is_mine: false, viewer: { liked: false, reposted: false, bookmarked: false }, ...over,
});

describe("PostCard", () => {
  it("always shows the claim label, the place and the author", () => {
    render(<PostCard post={post()} />);
    expect(screen.getByText("User allegation")).toBeInTheDocument();
    expect(screen.getByText("Markacho, Koderma, Jharkhand")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Asha Devi" })).toHaveAttribute("href", "/u/asha");
  });
  it("refuses to render media from unsafe URL schemes", () => {
    const { container } = render(<PostCard post={post({ media: [{ id: "m", kind: "image", url: "javascript:alert(1)" }] })} />);
    expect(container.querySelector("img[alt^='Photo']")).toBeNull();
  });
  it("renders https media and marks private posts", () => {
    const { container } = render(<PostCard post={post({ visibility: "private", media: [{ id: "m", kind: "image", url: "https://cdn.example/x.jpg" }] })} />);
    expect(container.querySelector("img[alt^='Photo']")).toHaveAttribute("src", "https://cdn.example/x.jpg");
    expect(screen.getByText("Only you")).toBeInTheDocument();
  });
});
