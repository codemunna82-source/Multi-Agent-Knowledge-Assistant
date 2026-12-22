import type { Metadata } from "next";
import { PageHeader } from "@/components/page-header";
import { NoticesView } from "@/features/moderation/notices-view";

export const metadata: Metadata = { title: "Moderation notices" };

export default function NoticesPage() {
  return (
    <>
      <PageHeader title="Moderation notices" subtitle="Decisions about your posts or account, and how to appeal" />
      <NoticesView />
    </>
  );
}
