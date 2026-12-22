import type { Metadata } from "next";
import { PageHeader } from "@/components/page-header";
import { MethodologyView } from "@/features/trending/methodology-view";

export const metadata: Metadata = { title: "How trending works" };

export default function HowTrendingPage() {
  return (
    <>
      <PageHeader title="How trending works" />
      <MethodologyView />
    </>
  );
}
