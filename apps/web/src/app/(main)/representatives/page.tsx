import type { Metadata } from "next";
import { PageHeader } from "@/components/page-header";
import { DirectoryView } from "@/features/representatives/directory-view";

export const metadata: Metadata = { title: "Representatives" };

export default function RepresentativesPage() {
  return (
    <>
      <PageHeader title="Representatives" subtitle="Every entry links to its source" />
      <DirectoryView />
    </>
  );
}
