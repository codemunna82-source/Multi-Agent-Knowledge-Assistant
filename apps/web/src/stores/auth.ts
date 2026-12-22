import { create } from "zustand";

export type AuthStatus = "unknown" | "anonymous" | "authenticated";

/** The access token lives in memory only. The refresh token is an HttpOnly cookie JavaScript cannot read. */
type AuthState = {
  status: AuthStatus;
  accessToken: string | null;
  setToken: (token: string) => void;
  clear: () => void;
};

export const useAuth = create<AuthState>((set) => ({
  status: "unknown",
  accessToken: null,
  setToken: (accessToken) => set({ accessToken, status: "authenticated" }),
  clear: () => set({ accessToken: null, status: "anonymous" }),
}));
