import createClient, { type Middleware } from "openapi-fetch";
import type { components, paths } from "./api-types";
import { useAuth } from "@/stores/auth";

export type Schemas = components["schemas"];
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const CSRF = { "X-Requested-With": "civic-web" } as const;

/** One refresh at a time, even when several requests fail together. */
let refreshing: Promise<boolean> | null = null;

export async function refreshSession(): Promise<boolean> {
  refreshing ??= (async () => {
    try {
      const res = await fetch(`${API_URL}/api/v1/auth/refresh`, { method: "POST", credentials: "include", headers: CSRF });
      if (!res.ok) {
        useAuth.getState().clear();
        return false;
      }
      const body = (await res.json()) as Schemas["TokenOut"];
      useAuth.getState().setToken(body.access_token);
      return true;
    } catch {
      useAuth.getState().clear();
      return false;
    } finally {
      setTimeout(() => (refreshing = null), 0);
    }
  })();
  return refreshing;
}

const auth: Middleware = {
  onRequest({ request }) {
    const token = useAuth.getState().accessToken;
    if (token) request.headers.set("Authorization", `Bearer ${token}`);
    return request;
  },
  async onResponse({ request, response }) {
    const isAuthCall = new URL(request.url).pathname.startsWith("/api/v1/auth/");
    if (response.status !== 401 || isAuthCall || request.headers.get("x-retried")) return response;
    if (!(await refreshSession())) return response;
    const retry = new Request(request, { headers: new Headers(request.headers) });
    retry.headers.set("Authorization", `Bearer ${useAuth.getState().accessToken}`);
    retry.headers.set("x-retried", "1");
    return fetch(retry);
  },
};

export const api = createClient<paths>({ baseUrl: API_URL, credentials: "include" });
api.use(auth);

export async function logout() {
  try {
    await fetch(`${API_URL}/api/v1/auth/logout`, { method: "POST", credentials: "include", headers: CSRF });
  } finally {
    useAuth.getState().clear();
  }
}

/** Human message from the API's error envelope. */
export function errorMessage(error: unknown, fallback = "Something went wrong. Please try again."): string {
  const e = error as { message?: string } | undefined;
  return e?.message ?? fallback;
}
