import { render, screen } from "@testing-library/react";
import { ClaimBadge } from "./claim-badge";

describe("ClaimBadge", () => {
  it.each([
    ["verified_fact", "Verified fact"],
    ["user_allegation", "User allegation"],
    ["opinion", "Opinion"],
  ] as const)("shows a text label for %s so colour is never the only signal", (type, label) => {
    render(<ClaimBadge type={type} />);
    expect(screen.getByText(label)).toBeInTheDocument();
  });

  it("explains an allegation is not established fact", () => {
    render(<ClaimBadge type="user_allegation" />);
    expect(screen.getByText("User allegation").closest("span")).toHaveAttribute("title", expect.stringContaining("Not established as fact"));
  });
});
