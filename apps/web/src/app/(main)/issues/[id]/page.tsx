import { PageHeader } from "@/components/page-header";
import { IssueView } from "@/features/issues/issue-view";

export default async function IssuePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <>
      <PageHeader title="Issue" />
      <IssueView id={id} />
    </>
  );
}
