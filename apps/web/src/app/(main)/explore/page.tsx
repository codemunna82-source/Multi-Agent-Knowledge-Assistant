import type { Metadata } from "next";
import { PageHeader } from "@/components/page-header";
import { ExploreFeed } from "@/features/feed/feeds";

export const metadata: Metadata = { title: "Explore" };

export default function ExplorePage() {
  return (
    <>
      <PageHeader title="Explore" />
      <ExploreFeed />
    </>
  );
}
