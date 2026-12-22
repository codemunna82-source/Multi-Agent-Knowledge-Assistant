import type { Metadata } from "next";
import { PageHeader } from "@/components/page-header";
import { RequireAuth } from "@/features/auth/require-auth";
import { NotificationsView } from "@/features/social/notifications-view";

export const metadata: Metadata = { title: "Notifications" };

export default function NotificationsPage() {
  return (
    <>
      <PageHeader title="Notifications" />
      <RequireAuth>
        <NotificationsView />
      </RequireAuth>
    </>
  );
}
