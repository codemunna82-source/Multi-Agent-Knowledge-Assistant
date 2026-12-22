import { PageHeader } from "@/components/page-header";
import { PostThread } from "@/features/social/post-thread";

export default async function PostPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <>
      <PageHeader title="Post" />
      <PostThread id={id} />
    </>
  );
}
