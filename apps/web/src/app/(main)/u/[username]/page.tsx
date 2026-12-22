import { PageHeader } from "@/components/page-header";
import { ProfileView } from "@/features/profile/profile-view";

export default async function UserPage({ params }: { params: Promise<{ username: string }> }) {
  const { username } = await params;
  return (
    <>
      <PageHeader title={`@${username}`} />
      <ProfileView username={username} />
    </>
  );
}
