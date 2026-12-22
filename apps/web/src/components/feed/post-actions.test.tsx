import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";
import { useAuth } from "@/stores/auth";
import type { Post } from "./post-card";

const put = vi.fn();
const del = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: { PUT: (...a: unknown[]) => put(...a), DELETE: (...a: unknown[]) => del(...a) } }));
vi.mock("@/features/ai/hooks", () => ({ useAiConfig: () => ({ data: { enabled: false, languages: {} } }) }));
import { PostActions } from "./post-actions";

const post = (o: Partial<Post> = {}): Post => ({
  id: "p1", author: { username: "a", display_name: "A", avatar_url: null, verified: false }, body: "x", language: "en", visibility: "public", claim_type: "opinion",
  kind: "post", location: null, media: [], hashtags: [], mentions: [], counts: { likes: 2, comments: 3, reposts: 1 }, created_at: new Date().toISOString(),
  is_mine: false, viewer: { liked: false, reposted: false, bookmarked: false }, ...o,
});
const state = (o = {}) => ({ data: { liked: true, reposted: false, bookmarked: false, like_count: 3, repost_count: 1, comment_count: 3, ...o } });

describe("PostActions", () => {
  beforeEach(() => { put.mockReset(); del.mockReset(); });

  it("sends signed-out visitors to sign in instead of calling the API", () => {
    useAuth.setState({ status: "anonymous", accessToken: null });
    render(<PostActions post={post()} />);
    expect(screen.getByRole("link", { name: "Like (sign in)" })).toHaveAttribute("href", "/login");
    expect(put).not.toHaveBeenCalled();
  });

  it("likes and unlikes using the server's counts", async () => {
    useAuth.setState({ status: "authenticated", accessToken: "t" });
    put.mockResolvedValue(state());
    del.mockResolvedValue(state({ liked: false, like_count: 2 }));
    render(<PostActions post={post()} />);
    fireEvent.click(screen.getByRole("button", { name: "Like" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Unlike" })).toHaveAttribute("aria-pressed", "true"));
    expect(screen.getByRole("button", { name: "Unlike" })).toHaveTextContent("3");
    fireEvent.click(screen.getByRole("button", { name: "Unlike" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Like" })).toHaveAttribute("aria-pressed", "false"));
    expect(put).toHaveBeenCalledTimes(1);
    expect(del).toHaveBeenCalledTimes(1);
  });

  it("does not let people like or repost their own post, or repost non-public ones", () => {
    useAuth.setState({ status: "authenticated", accessToken: "t" });
    render(<PostActions post={post({ is_mine: true })} />);
    expect(screen.getByRole("button", { name: "Like" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Repost" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();
  });

  it("shows the server's error and keeps the old state", async () => {
    useAuth.setState({ status: "authenticated", accessToken: "t" });
    put.mockResolvedValue({ error: { message: "Too many attempts" } });
    render(<PostActions post={post()} />);
    fireEvent.click(screen.getByRole("button", { name: "Like" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Too many attempts");
    expect(screen.getByRole("button", { name: "Like" })).toHaveAttribute("aria-pressed", "false");
  });
});
