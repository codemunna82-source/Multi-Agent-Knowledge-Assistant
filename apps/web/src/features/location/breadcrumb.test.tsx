import { render, screen } from "@testing-library/react";
import { loc } from "@/test/test-utils";
import { LocationBreadcrumb } from "./breadcrumb";

describe("LocationBreadcrumb", () => {
  it("omits the country and marks the last item", () => {
    render(<LocationBreadcrumb path={[loc("1", "country", "India"), loc("2", "state", "Jharkhand"), loc("3", "district", "Koderma")]} />);
    expect(screen.queryByText("India")).not.toBeInTheDocument();
    expect(screen.getByText("Koderma")).toHaveClass("font-semibold");
  });
  it("renders nothing for an empty path", () => {
    const { container } = render(<LocationBreadcrumb path={[]} />);
    expect(container).toBeEmptyDOMElement();
  });
});
