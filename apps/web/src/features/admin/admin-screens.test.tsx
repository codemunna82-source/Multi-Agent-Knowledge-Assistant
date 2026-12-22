import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";
import { DirectoryAdmin } from "./directory-admin";
import { ReportsQueue } from "./reports-queue";

const get = vi.fn();
const post = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: { GET: (...a: unknown[]) => get(...a), POST: (...a: unknown[]) => post(...a), PATCH: vi.fn(), DELETE: vi.fn() } }));
vi.mock("@/features/auth/use-session", () => ({ useMe: () => ({ data: { role: "content_moderator" } }) }));
vi.mock("@/features/location/location-picker", () => ({ LocationPicker: () => <p>picker</p> }));

const wrap = (ui: React.ReactElement) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider>);

const holder = { id: "h1", full_name: "Asha Verma", party: null, photo_url: null, term_start: "2024-01-01", term_end: null, is_current: true, official_contact: {}, social_links: {}, source_url: "https://example.gov.in/a", verified: false, verified_at: null };

describe("directory editor", () => {
  it("finds an office, shows who holds it and whether that was verified, and ends a term", async () => {
    get.mockImplementation(async (path: string) => {
      if (path === "/api/v1/representatives/search") return { data: [{ id: "o1", title: "Block Development Officer", area: "Markacho", constituency: null }] };
      return { data: { id: "o1", title: "Block Development Officer", area: "Markacho", holders: [holder], past_holders: [] } };
    });
    post.mockResolvedValue({ data: undefined });
    wrap(<DirectoryAdmin />);
    fireEvent.change(screen.getByLabelText("Find an office or person"), { target: { value: "block" } });
    fireEvent.click(await screen.findByRole("button", { name: /Block Development Officer/ }));
    expect(await screen.findByText("Asha Verma")).toBeInTheDocument();
    expect(screen.getByText(/Not verified yet/)).toBeInTheDocument();
    expect(screen.queryByText("Rename or switch off a place")).toBeNull(); // super admin only
    const end = screen.getByLabelText("Term ended on");
    fireEvent.change(end, { target: { value: "2026-12-01" } });
    fireEvent.click(screen.getByRole("button", { name: "End term" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/api/v1/admin/directory/holders/{holder_id}/end-term", { params: { path: { holder_id: "h1" } }, body: { term_end: "2026-12-01" } }));
  });
});

describe("report queue suggestions", () => {
  it("shows automatic suggestions only when asked, labelled as suggestions", async () => {
    const item = { id: "r1", target_type: "post", target_id: "p1", target_state: "visible", reason: "spam", detail: null, status: "open", created_at: new Date().toISOString(), people_reporting: 2, preview: "Call 9876543210" };
    get.mockImplementation(async (path: string) => {
      if (path === "/api/v1/admin/reports") return { data: { items: [item] } };
      return { data: { flags: [{ kind: "phone_number", source: "rule", note: "n" }], ai_enabled: false, checked_text_chars: 15, notice: "Automatic suggestions only." } };
    });
    wrap(<ReportsQueue />);
    expect(await screen.findByText("Call 9876543210")).toBeInTheDocument();
    expect(screen.queryByText(/phone number/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Show automatic suggestions" }));
    expect(await screen.findByText(/rules only; AI is off/)).toBeInTheDocument();
    expect(screen.getByText(/phone number/)).toBeInTheDocument();
    expect(screen.getByText("Automatic suggestions only.")).toBeInTheDocument();
  });
});
