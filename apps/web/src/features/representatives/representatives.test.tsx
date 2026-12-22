import { render, screen } from "@testing-library/react";
import { safeHref } from "@/lib/safe-url";
import { OfficeCard } from "./office-card";
import type { Schemas } from "@/lib/api";

const holder = (o: Partial<Schemas["HolderOut"]> = {}): Schemas["HolderOut"] => ({
  id: "h", full_name: "Test Person", party: "Test Party", photo_url: null, term_start: "2024-06-04", term_end: null, is_current: true,
  official_contact: { email: "a@example.test", website: "javascript:alert(1)" }, social_links: {}, source_url: "https://example.test/s", verified: false, verified_at: null, ...o,
});
const office = (o: Partial<Schemas["OfficeOut"]> = {}): Schemas["OfficeOut"] => ({
  id: "o", title: "Test MP", kind: "elected", level: "national", area: null, constituency: "Test LS", constituency_partial: false, department: null,
  responsibilities: "Duties", responsibilities_source_url: "https://example.test/d", holders: [holder()], ...o,
});

describe("representatives UI", () => {
  it("labels unchecked records and links the source", () => {
    render(<OfficeCard office={office()} />);
    expect(screen.getByText("Not yet checked")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /Source/ })[0]).toHaveAttribute("href", "https://example.test/s");
  });
  it("shows the checked label once a reviewer verified", () => {
    render(<OfficeCard office={office({ holders: [holder({ verified: true })] })} />);
    expect(screen.getByText("Checked against source")).toBeInTheDocument();
  });
  it("warns when a constituency covers only part of the area", () => {
    render(<OfficeCard office={office({ constituency_partial: true })} />);
    expect(screen.getByRole("note")).toHaveTextContent(/only part of this area/);
  });
  it("never turns unsafe contact values into links", () => {
    render(<OfficeCard office={office()} />);
    expect(screen.getByRole("link", { name: "a@example.test" })).toHaveAttribute("href", "mailto:a@example.test");
    expect(screen.queryByRole("link", { name: /javascript/ })).toBeNull();
  });
  it("says so when no holder is recorded", () => {
    render(<OfficeCard office={office({ holders: [] })} />);
    expect(screen.getByText(/No current holder/)).toBeInTheDocument();
  });
  it("only allows http(s) links", () => {
    expect(safeHref("https://a.test/x")).toBe("https://a.test/x");
    for (const bad of ["javascript:alert(1)", "data:text/html,x", "ftp://a.test", "not a url", null, ""]) expect(safeHref(bad as string)).toBeNull();
  });
});
