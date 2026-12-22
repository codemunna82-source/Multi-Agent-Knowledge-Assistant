import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { vi } from "vitest";
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: vi.fn() }) }));
const post = vi.fn().mockResolvedValue({});
vi.mock("@/lib/api", async (o) => ({ ...(await o<typeof import("@/lib/api")>()), api: { GET: vi.fn(), POST: (...a: unknown[]) => post(...a) } }));
import { PrivacyPanel } from "./privacy-panel";

describe("privacy panel", () => {
  it("only enables erasure after the exact word is typed", async () => {
    render(<QueryClientProvider client={new QueryClient()}><PrivacyPanel /></QueryClientProvider>);
    await userEvent.click(screen.getByRole("button", { name: "Delete my account" }));
    const go = screen.getByRole("button", { name: "Erase my account now" });
    expect(go).toBeDisabled();
    await userEvent.type(screen.getByLabelText(/Type DELETE/), "delete");
    expect(go).toBeDisabled();
    await userEvent.clear(screen.getByLabelText(/Type DELETE/));
    await userEvent.type(screen.getByLabelText(/Type DELETE/), "DELETE");
    expect(go).toBeEnabled();
    expect(post).not.toHaveBeenCalled();
  });
});
