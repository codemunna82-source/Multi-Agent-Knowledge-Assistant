"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { useAuth } from "@/stores/auth";
import { useBootstrapSession } from "./use-session";

export function RequireAuth({ children }: { children: React.ReactNode }) {
  const status = useBootstrapSession();
  const router = useRouter();
  const token = useAuth((s) => s.accessToken);
  useEffect(() => {
    if (status === "anonymous") router.replace("/login");
  }, [status, router]);
  if (status !== "authenticated" || !token) return <p className="p-6 text-sm text-ink-2" role="status">Checking your session…</p>;
  return <>{children}</>;
}
