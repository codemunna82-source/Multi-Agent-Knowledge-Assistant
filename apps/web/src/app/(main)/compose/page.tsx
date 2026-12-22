"use client";

import { useRouter } from "next/navigation";
import { PageHeader } from "@/components/page-header";
import { RequireAuth } from "@/features/auth/require-auth";
import { Composer } from "@/features/feed/composer";

export default function ComposePage() {
  const router = useRouter();
  return (
    <>
      <PageHeader title="Create a post" />
      <RequireAuth>
        <Composer onPosted={() => router.push("/")} />
      </RequireAuth>
    </>
  );
}
