import { PageHeader } from "@/components/page-header";
import { HomeView } from "@/features/feed/home-view";

export default function HomePage() {
  return (
    <>
      <PageHeader title="Home" />
      <HomeView />
    </>
  );
}
