import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";
import { LiveProvider, UnreadBadge } from "@/components/layout/live-provider";
import { useAuth } from "@/stores/auth";

const post = vi.fn();
const get = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: { POST: (...a: unknown[]) => post(...a), GET: (...a: unknown[]) => get(...a) } }));

class FakeSocket {
  static last: FakeSocket;
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  constructor(public url: string) {
    FakeSocket.last = this;
  }
  close() {
    this.onclose?.();
  }
}

describe("live events", () => {
  beforeEach(() => {
    vi.stubGlobal("WebSocket", FakeSocket);
    useAuth.setState({ status: "authenticated", accessToken: "t" });
    post.mockResolvedValue({ data: { ticket: "tick et" } });
    get.mockResolvedValue({ data: { count: 2 } });
  });

  it("connects with a one-time ticket (never the access token) and refreshes the unread badge on a notification event", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <LiveProvider>
          <UnreadBadge />
        </LiveProvider>
      </QueryClientProvider>,
    );
    expect(await screen.findByText("2 unread")).toBeInTheDocument();
    await waitFor(() => expect(FakeSocket.last).toBeDefined());
    expect(FakeSocket.last.url).toContain("/api/v1/ws?ticket=tick%20et");
    expect(FakeSocket.last.url).not.toContain("t&");
    get.mockResolvedValue({ data: { count: 3 } });
    act(() => {
      FakeSocket.last.onopen?.();
      FakeSocket.last.onmessage?.({ data: JSON.stringify({ type: "notification" }) });
    });
    expect(await screen.findByText("3 unread")).toBeInTheDocument();
  });

  it("does nothing for signed-out visitors", () => {
    useAuth.setState({ status: "anonymous", accessToken: null });
    post.mockClear();
    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <LiveProvider>
          <UnreadBadge />
        </LiveProvider>
      </QueryClientProvider>,
    );
    expect(post).not.toHaveBeenCalled();
    expect(screen.queryByText(/unread/)).toBeNull();
  });
});
