import { render, screen } from "@testing-library/react";
import { RichText } from "./rich-text";

describe("RichText", () => {
  it("shows markup literally instead of rendering it", () => {
    const { container } = render(<RichText text={'<img src=x onerror=alert(1)> <script>boom()</script>'} />);
    expect(container.querySelector("img, script")).toBeNull();
    expect(container.textContent).toContain("<script>boom()</script>");
  });
  it("styles hashtags including Devanagari ones", () => {
    render(<RichText text="सड़क #मरकच्चो और #FixRoads" />);
    expect(screen.getByText("#मरकच्चो")).toBeInTheDocument();
    expect(screen.getByText("#FixRoads")).toBeInTheDocument();
  });
  it("links only mentions the server confirmed", () => {
    render(<RichText text="hi @asha_k and @ghost_user" mentions={["Asha_K"]} />);
    expect(screen.getByRole("link", { name: "@asha_k" })).toHaveAttribute("href", "/u/asha_k");
    expect(screen.queryByRole("link", { name: "@ghost_user" })).toBeNull();
  });
  it("does not treat a javascript: look-alike as a link", () => {
    render(<RichText text="@x javascript:alert(1)" mentions={[]} />);
    expect(screen.queryByRole("link")).toBeNull();
  });
});
