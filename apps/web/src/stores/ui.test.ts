import { applyTheme, useUi } from "./ui";

describe("theme store", () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.removeAttribute("data-theme");
    useUi.setState({ theme: "system" });
  });

  it("applies and persists an explicit theme", () => {
    useUi.getState().setTheme("dark");
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
    expect(localStorage.getItem("civic-theme")).toBe("dark");
  });

  it("returns to system theme and clears storage", () => {
    useUi.getState().setTheme("light");
    useUi.getState().setTheme("system");
    expect(document.documentElement.hasAttribute("data-theme")).toBe(false);
    expect(localStorage.getItem("civic-theme")).toBeNull();
  });

  it("hydrates from storage and ignores junk values", () => {
    localStorage.setItem("civic-theme", "dark");
    useUi.getState().hydrate();
    expect(useUi.getState().theme).toBe("dark");
    localStorage.setItem("civic-theme", "purple");
    useUi.getState().hydrate();
    expect(useUi.getState().theme).toBe("system");
  });

  it("applyTheme only touches the given root", () => {
    const el = document.createElement("div");
    applyTheme("light", el);
    expect(el.getAttribute("data-theme")).toBe("light");
  });
});
