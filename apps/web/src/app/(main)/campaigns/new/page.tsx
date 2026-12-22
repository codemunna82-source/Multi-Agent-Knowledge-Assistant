import type { Metadata } from "next";
import { PageHeader } from "@/components/page-header";
import { CampaignForm } from "@/features/campaigns/campaign-form";

export const metadata: Metadata = { title: "Start a campaign" };

export default function NewCampaignPage() {
  return (
    <>
      <PageHeader title="Start a campaign" />
      <CampaignForm />
    </>
  );
}
