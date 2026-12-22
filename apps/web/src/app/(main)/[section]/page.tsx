import { notFound } from "next/navigation";
import { PageHeader } from "@/components/page-header";
import { EmptyState } from "@/components/ui/empty-state";
import { EXTRA_PAGES, NAV_ITEMS, SECTION_SLUGS } from "@/lib/nav";

export const dynamicParams = false;
export const generateStaticParams = () => SECTION_SLUGS.map((section) => ({ section }));

const lookup = (slug: string) => {
  const nav = NAV_ITEMS.find((n) => n.slug === slug);
  return nav ? { label: nav.label, phase: nav.phase, blurb: nav.blurb, icon: nav.icon } : EXTRA_PAGES[slug] && { ...EXTRA_PAGES[slug], icon: undefined };
};

export async function generateMetadata({ params }: { params: Promise<{ section: string }> }) {
  const page = lookup((await params).section);
  return { title: page?.label ?? "Not found" };
}

export default async function SectionPage({ params }: { params: Promise<{ section: string }> }) {
  const page = lookup((await params).section);
  if (!page) notFound();
  return (
    <>
      <PageHeader title={page.label} />
      <EmptyState icon={page.icon} title={`Built in phase ${page.phase}`}>{page.blurb}</EmptyState>
    </>
  );
}
