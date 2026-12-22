"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { api, refreshSession } from "@/lib/api";
import { useAuth } from "@/stores/auth";

/** Restores a session on first load from the refresh cookie. */
export function useBootstrapSession() {
  const status = useAuth((s) => s.status);
  useEffect(() => {
    if (useAuth.getState().status === "unknown") void refreshSession();
  }, []);
  return status;
}

export function useMe() {
  const status = useAuth((s) => s.status);
  return useQuery({
    queryKey: ["me"],
    enabled: status === "authenticated",
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/me");
      if (error) throw error;
      return data;
    },
  });
}
