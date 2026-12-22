import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, vi } from "vitest";
import { useAuth } from "@/stores/auth";
import { renderWithClient } from "@/test/test-utils";
import { LoginForm } from "./login-form";

const POST = vi.fn();
const replace = vi.fn();
vi.mock("@/lib/api", () => ({ api: { POST: (...a: unknown[]) => POST(...a) }, errorMessage: (e: { message?: string }) => e?.message ?? "fallback" }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }) }));

beforeEach(() => {
  POST.mockReset();
  replace.mockReset();
  useAuth.setState({ status: "anonymous", accessToken: null });
});

describe("LoginForm", () => {
  it("keeps the button disabled until a full number is typed", async () => {
    renderWithClient(<LoginForm />);
    const btn = screen.getByRole("button", { name: "Send code" });
    expect(btn).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Mobile number"), "98765 43210");
    expect(btn).toBeEnabled();
  });

  it("sends the code, verifies it, stores the token in memory and routes new users to onboarding", async () => {
    POST.mockResolvedValueOnce({ data: { sent: true } }).mockResolvedValueOnce({ data: { access_token: "tok", is_new_user: true } });
    renderWithClient(<LoginForm />);
    await userEvent.type(screen.getByLabelText("Mobile number"), "9876543210");
    await userEvent.click(screen.getByRole("button", { name: "Send code" }));
    await userEvent.type(await screen.findByLabelText("6-digit code"), "12ab3456");
    expect(screen.getByLabelText("6-digit code")).toHaveValue("123456"); // digits only
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/onboarding"));
    expect(POST).toHaveBeenLastCalledWith("/api/v1/auth/otp/verify", { body: { phone: "9876543210", code: "123456" } });
    expect(useAuth.getState()).toMatchObject({ status: "authenticated", accessToken: "tok" });
    expect(localStorage.length).toBe(0); // nothing persisted where scripts could read it
  });

  it("returning users go to My Location", async () => {
    POST.mockResolvedValueOnce({ data: {} }).mockResolvedValueOnce({ data: { access_token: "t", is_new_user: false } });
    renderWithClient(<LoginForm />);
    await userEvent.type(screen.getByLabelText("Mobile number"), "9876543210");
    await userEvent.click(screen.getByRole("button", { name: "Send code" }));
    await userEvent.type(await screen.findByLabelText("6-digit code"), "111111");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/my-location"));
  });

  it("shows the server's message for a wrong code and stays signed out", async () => {
    POST.mockResolvedValueOnce({ data: {} }).mockResolvedValueOnce({ error: { message: "That code is incorrect or has expired" } });
    renderWithClient(<LoginForm />);
    await userEvent.type(screen.getByLabelText("Mobile number"), "9876543210");
    await userEvent.click(screen.getByRole("button", { name: "Send code" }));
    await userEvent.type(await screen.findByLabelText("6-digit code"), "000000");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("incorrect or has expired");
    expect(useAuth.getState().status).toBe("anonymous");
    expect(replace).not.toHaveBeenCalled();
  });

  it("surfaces a rate-limit error from the code request and does not advance", async () => {
    POST.mockResolvedValueOnce({ error: { message: "Too many attempts. Please wait and try again." } });
    renderWithClient(<LoginForm />);
    await userEvent.type(screen.getByLabelText("Mobile number"), "9876543210");
    await userEvent.click(screen.getByRole("button", { name: "Send code" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Too many attempts");
    expect(screen.queryByLabelText("6-digit code")).not.toBeInTheDocument();
  });
});
