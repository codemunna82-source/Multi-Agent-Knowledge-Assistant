import { render, screen } from "@testing-library/react";
import { vi } from "vitest";
import { useAuth } from "@/stores/auth";
import { ACTIONS_FOR, STAFF_ROLES, isStaff } from "./rules";
import { ReportButton } from "./report-button";

describe("roles and actions", () => {
  it("knows who is staff", () => {
    for (const r of STAFF_ROLES) expect(isStaff(r)).toBe(true);
    for (const r of ["citizen", "representative_responder", "", null, undefined]) expect(isStaff(r)).toBe(false);
  });
  it("offers only sensible actions per item", () => {
    expect(ACTIONS_FOR.user).toContain("suspend_user");
    expect(ACTIONS_FOR.post).not.toContain("suspend_user");
    expect(ACTIONS_FOR.campaign).not.toContain("hold");
  });
});

describe("report button", () => {
  it("sends signed-out people to sign in", () => {
    useAuth.setState({ status: "anonymous" } as never);
    render(<ReportButton targetType="post" targetId="p1" />);
    expect(screen.getByRole("link", { name: "Report (sign in)" })).toHaveAttribute("href", "/login");
  });
  it("tells people that many reports do not act by themselves", async () => {
    useAuth.setState({ status: "authenticated" } as never);
    const post = vi.fn().mockResolvedValue({ data: { id: "r1" } });
    vi.doMock("@/lib/api", async (o) => ({ ...(await o<typeof import("@/lib/api")>()), api: { POST: post } }));
    const { default: userEvent } = await import("@testing-library/user-event");
    render(<ReportButton targetType="post" targetId="p1" />);
    await userEvent.click(screen.getByRole("button", { name: "Report" }));
    expect(screen.getByText(/not told who reported/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send report" })).toBeInTheDocument();
  });
});
