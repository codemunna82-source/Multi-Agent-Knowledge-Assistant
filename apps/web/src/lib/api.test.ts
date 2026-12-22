import { afterEach, beforeEach, vi } from "vitest";
import { useAuth } from "@/stores/auth";
import { refreshSession } from "./api";

const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

describe("refreshSession", () => {
  beforeEach(() => useAuth.setState({ status: "unknown", accessToken: null }));
  afterEach(() => vi.unstubAllGlobals());

  it("sends the CSRF header with credentials and stores the new token", async () => {
    const f = vi.fn().mockResolvedValue(json(200, { access_token: "new", is_new_user: false }));
    vi.stubGlobal("fetch", f);
    expect(await refreshSession()).toBe(true);
    const [url, init] = f.mock.calls[0];
    expect(String(url)).toMatch(/\/api\/v1\/auth\/refresh$/);
    expect(init).toMatchObject({ method: "POST", credentials: "include", headers: { "X-Requested-With": "civic-web" } });
    expect(useAuth.getState()).toMatchObject({ status: "authenticated", accessToken: "new" });
  });

  it("marks the visitor anonymous when there is no valid session", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(401, { code: "invalid_session" })));
    await new Promise((r) => setTimeout(r, 5));
    expect(await refreshSession()).toBe(false);
    expect(useAuth.getState()).toMatchObject({ status: "anonymous", accessToken: null });
  });

  it("treats a network failure as signed out rather than throwing", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    await new Promise((r) => setTimeout(r, 5));
    expect(await refreshSession()).toBe(false);
    expect(useAuth.getState().status).toBe("anonymous");
  });

  it("de-duplicates concurrent refreshes into one request", async () => {
    const f = vi.fn().mockResolvedValue(json(200, { access_token: "x", is_new_user: false }));
    vi.stubGlobal("fetch", f);
    await new Promise((r) => setTimeout(r, 5));
    await Promise.all([refreshSession(), refreshSession(), refreshSession()]);
    expect(f).toHaveBeenCalledTimes(1);
  });
});
