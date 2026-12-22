import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, vi } from "vitest";
import { loc, renderWithClient } from "@/test/test-utils";
import { LocationPicker } from "./location-picker";

const GET = vi.fn();
vi.mock("@/lib/api", () => ({ api: { GET: (...a: unknown[]) => GET(...a) } }));

const JH = loc("jh", "state", "Jharkhand");
const BR = loc("br", "state", "Bihar");
const KOD = loc("kod", "district", "Koderma");
const MARK = loc("mark", "block", "Markacho", { local_label: "Prakhand", name_hi: "मरकच्चो" });

beforeEach(() => {
  GET.mockReset();
  GET.mockImplementation(async (url: string, opts?: { params?: { path?: { location_id: string } } }) => {
    if (url === "/api/v1/geo/states") return { data: [BR, JH] };
    const id = opts?.params?.path?.location_id;
    const kids: Record<string, unknown[]> = { jh: [KOD], kod: [MARK], mark: [], br: [] };
    return { data: { items: kids[id ?? ""] ?? [], next_cursor: null } };
  });
});

describe("LocationPicker", () => {
  it("walks down the hierarchy, labelling each step from the data, and reports the deepest choice", async () => {
    const onSelect = vi.fn();
    renderWithClient(<LocationPicker onSelect={onSelect} />);
    const state = await screen.findByLabelText("State");
    await waitFor(() => expect(screen.getByRole("option", { name: "Jharkhand" })).toBeInTheDocument());
    await userEvent.selectOptions(state, "jh");
    await userEvent.selectOptions(await screen.findByLabelText("District"), "kod");
    const block = await screen.findByLabelText("Prakhand"); // uses the state's own term
    expect(screen.getByRole("option", { name: "Markacho (मरकच्चो)" })).toBeInTheDocument();
    await userEvent.selectOptions(block, "mark");
    await waitFor(() => expect(onSelect).toHaveBeenLastCalledWith(MARK, [JH, KOD, MARK]));
    expect(screen.queryByLabelText("Ward")).not.toBeInTheDocument(); // no children below a block in this data
  });

  it("changing the state discards deeper choices", async () => {
    const onSelect = vi.fn();
    renderWithClient(<LocationPicker onSelect={onSelect} />);
    await waitFor(() => expect(screen.getByRole("option", { name: "Jharkhand" })).toBeInTheDocument());
    await userEvent.selectOptions(screen.getByLabelText("State"), "jh");
    await userEvent.selectOptions(await screen.findByLabelText("District"), "kod");
    await userEvent.selectOptions(screen.getByLabelText("State"), "br");
    await waitFor(() => expect(onSelect).toHaveBeenLastCalledWith(BR, [BR]));
    expect(screen.queryByLabelText("District")).not.toBeInTheDocument();
  });

  it("shows an accessible error when the list cannot load", async () => {
    GET.mockResolvedValue({ error: { message: "down" } });
    renderWithClient(<LocationPicker onSelect={vi.fn()} />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/could not load/i);
  });

  it("uses device location only when asked and falls back gracefully when denied", async () => {
    const getCurrentPosition = vi.fn((_ok: unknown, fail: () => void) => fail());
    vi.stubGlobal("navigator", { ...navigator, geolocation: { getCurrentPosition } });
    renderWithClient(<LocationPicker onSelect={vi.fn()} />);
    expect(getCurrentPosition).not.toHaveBeenCalled(); // no prompt on load
    await userEvent.click(screen.getByRole("button", { name: /use my current location/i }));
    expect(await screen.findByText(/permission was not given/i)).toBeInTheDocument();
    vi.unstubAllGlobals();
  });
});
