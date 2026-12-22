import { fireEvent, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";
import { renderWithClient } from "@/test/test-utils";
import type { Post } from "@/components/feed/post-card";
import { FeedList } from "./feed-list";

const mk = (id: string): Post => ({
  id, author: { username: "a", display_name: "A", avatar_url: null, verified: false }, body: `post ${id}`, language: "en", visibility: "public",
  claim_type: "opinion", kind: "post", location: null, media: [], hashtags: [], mentions: [], counts: {} as Post["counts"], created_at: new Date().toISOString(), is_mine: false, viewer: { liked: false, reposted: false, bookmarked: false },
});

describe("FeedList", () => {
  it("loads pages with the cursor and appends them", async () => {
    const fetchPage = vi.fn(async (cursor: string | undefined) => (cursor ? { items: [mk("3")], next_cursor: null } : { items: [mk("1"), mk("2")], next_cursor: "c1" }));
    renderWithClient(<FeedList queryKey={["t1"]} fetchPage={fetchPage} />);
    expect(await screen.findByText("post 1")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Load more" }));
    expect(await screen.findByText("post 3")).toBeInTheDocument();
    expect(fetchPage).toHaveBeenLastCalledWith("c1");
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
    expect(screen.getAllByText(/^post /)).toHaveLength(3);
  });
  it("shows an empty state and an error with retry", async () => {
    renderWithClient(<FeedList queryKey={["t2"]} fetchPage={async () => ({ items: [], next_cursor: null })} empty="Quiet here." />);
    expect(await screen.findByText("Quiet here.")).toBeInTheDocument();
    let fail = true;
    renderWithClient(<FeedList queryKey={["t3"]} fetchPage={async () => { if (fail) throw new Error("boom"); return { items: [mk("9")] }; }} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("boom");
    fail = false;
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(screen.getByText("post 9")).toBeInTheDocument());
  });
});
