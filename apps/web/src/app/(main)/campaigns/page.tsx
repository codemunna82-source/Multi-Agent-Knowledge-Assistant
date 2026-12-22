import type { Metadata } from "next";
import { PageHeader } from "@/components/page-header";
import { CampaignsList } from "@/features/campaigns/campaigns-list";

export const metadata: Metadata = { title: "Campaigns" };

export default function CampaignsPage() {
  return (
    <>
      <PageHeader title="Campaigns" />
      <CampaignsList />
    </>
  );
}
