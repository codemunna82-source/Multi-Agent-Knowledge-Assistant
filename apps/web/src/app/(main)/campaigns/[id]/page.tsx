import { PageHeader } from "@/components/page-header";
import { CampaignView } from "@/features/campaigns/campaign-view";

export default async function CampaignPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <>
      <PageHeader title="Campaign" />
      <CampaignView id={id} />
    </>
  );
}
