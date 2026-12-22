import type { Metadata } from "next";
import { PageHeader } from "@/components/page-header";
import { IssuesList } from "@/features/issues/issues-list";

export const metadata: Metadata = { title: "Issues" };

export default function IssuesPage() {
  return (
    <>
      <PageHeader title="Issues" />
      <IssuesList />
    </>
  );
}
