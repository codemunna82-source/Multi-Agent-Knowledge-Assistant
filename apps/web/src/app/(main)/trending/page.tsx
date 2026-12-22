import type { Metadata } from "next";
import { PageHeader } from "@/components/page-header";
import { TrendingView } from "@/features/trending/trending-view";

export const metadata: Metadata = { title: "India Trending" };

export default function TrendingPage() {
  return (
    <>
      <PageHeader title="India Trending" subtitle="Different people, over time, from different places" />
      <TrendingView />
    </>
  );
}
