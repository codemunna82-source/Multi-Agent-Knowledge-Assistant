import { render, screen } from "@testing-library/react";
import { safeIntentUrl } from "./rules";
import { ShareButton } from "./share-button";
import { useAuth } from "@/stores/auth";

describe("share links", () => {
  it("only allows https links to the expected platforms", () => {
    expect(safeIntentUrl("https://twitter.com/intent/tweet?text=hi")).not.toBeNull();
    expect(safeIntentUrl("https://www.facebook.com/sharer/sharer.php?u=x")).not.toBeNull();
    for (const bad of ["javascript:alert(1)", "http://twitter.com/intent/tweet", "https://evil.example/intent", "https://twitter.com.evil.example/x", "", null, undefined, "not a url"]) {
      expect(safeIntentUrl(bad)).toBeNull();
    }
  });
});

describe("share button", () => {
  it("sends signed-out people to sign in instead of opening anything", () => {
    useAuth.setState({ status: "anonymous" } as never);
    render(<ShareButton subject="post" id="p1" />);
    expect(screen.getByRole("link", { name: "Share (sign in)" })).toHaveAttribute("href", "/login");
  });
  it("opens a panel that posts nothing until asked", async () => {
    useAuth.setState({ status: "authenticated" } as never);
    const { default: userEvent } = await import("@testing-library/user-event");
    render(<ShareButton subject="post" id="p1" />);
    await userEvent.click(screen.getByRole("button", { name: "Share" }));
    expect(screen.getByText(/exactly what is sent before anything is posted/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Post to X now/ })).toBeNull();
  });
});
