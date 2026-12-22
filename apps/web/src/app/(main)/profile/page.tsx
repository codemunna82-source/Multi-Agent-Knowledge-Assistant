import type { Metadata } from "next";
import { PageHeader } from "@/components/page-header";
import { RequireAuth } from "@/features/auth/require-auth";
import { OwnProfile } from "@/features/profile/own-profile";

export const metadata: Metadata = { title: "Profile" };

export default function ProfilePage() {
  return (
    <>
      <PageHeader title="Profile" />
      <RequireAuth>
        <OwnProfile />
      </RequireAuth>
    </>
  );
}
