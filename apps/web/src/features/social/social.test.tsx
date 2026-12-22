import { fireEvent, render, screen } from "@testing-library/react";
import { vi } from "vitest";
import { useAuth } from "@/stores/auth";
import { FollowButton } from "./follow-button";
import { notificationHref } from "./notifications-view";

vi.mock("@tanstack/react-query", async (orig) => ({ ...(await orig<typeof import("@tanstack/react-query")>()), useQueryClient: () => ({ invalidateQueries: vi.fn() }) }));
const put = vi.fn();
const del = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: { PUT: (...a: unknown[]) => put(...a), DELETE: (...a: unknown[]) => del(...a) } }));

describe("follow button", () => {
  it("asks signed-out visitors to sign in", () => {
    useAuth.setState({ status: "anonymous", accessToken: null });
    render(<FollowButton kind="user" id="asha" initial={false} />);
    expect(screen.getByRole("link", { name: "Follow" })).toHaveAttribute("href", "/login");
  });
  it("toggles by natural key", async () => {
    useAuth.setState({ status: "authenticated", accessToken: "t" });
    put.mockResolvedValue({ data: { following: true } });
    del.mockResolvedValue({ data: { following: false } });
    render(<FollowButton kind="user" id="asha" initial={false} />);
    fireEvent.click(screen.getByRole("button", { name: "Follow" }));
    expect(await screen.findByRole("button", { name: "Following" })).toHaveAttribute("aria-pressed", "true");
    expect(put).toHaveBeenCalledWith("/api/v1/follows/{kind}/{key}", { params: { path: { kind: "user", key: "asha" } } });
    fireEvent.click(screen.getByRole("button", { name: "Following" }));
    expect(await screen.findByRole("button", { name: "Follow" })).toBeInTheDocument();
  });
});

describe("notification links", () => {
  const n = (o: object) => ({ id: "n", type: "like", actor: { username: "bob", display_name: "Bob" }, target_type: null, target_id: null, snippet: null, created_at: "", read: false, ...o }) as never;
  it("opens the post, the follower's profile, or falls back to the list", () => {
    expect(notificationHref(n({ target_type: "post", target_id: "p9" }))).toBe("/post/p9");
    expect(notificationHref(n({ type: "follow" }))).toBe("/u/bob");
    expect(notificationHref(n({ type: "trending" }))).toBe("/notifications");
  });
});
