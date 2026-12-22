import { PageHeader } from "@/components/page-header";
import { OfficeView } from "@/features/representatives/office-view";

export default async function OfficePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <>
      <PageHeader title="Office" />
      <OfficeView id={id} />
    </>
  );
}
