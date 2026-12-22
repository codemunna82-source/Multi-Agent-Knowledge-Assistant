"use client";

import { useQuery } from "@tanstack/react-query";
import { CalendarDays, MapPin } from "lucide-react";
import { Avatar } from "@/components/ui/avatar";
import { EmptyState } from "@/components/ui/empty-state";
import { UserPosts } from "@/features/feed/feeds";
import { FollowButton } from "@/features/social/follow-button";
import { useMe } from "@/features/auth/use-session";
import { api } from "@/lib/api";
import { mediaUrl } from "@/lib/media-url";
import { useAuth } from "@/stores/auth";

export function ProfileView({ username }: { username: string }) {
  const token = useAuth((s) => s.accessToken);
  const me = useMe();
  const q = useQuery({
    queryKey: ["profile", username, Boolean(token)],
    queryFn: async () => {
      const { data, error, response } = await api.GET("/api/v1/users/{username}", { params: { path: { username } } });
      if (response.status === 404) return null;
      if (error || !data) throw new Error("Could not load this profile.");
      return data;
    },
  });
  if (q.isPending) return <p role="status" className="p-6 text-sm text-ink-2">Loading…</p>;
  if (q.isError) return <p role="alert" className="p-6 text-sm text-danger">Could not load this profile.</p>;
  if (!q.data) return <EmptyState title="Profile not found">This person does not exist or is not available.</EmptyState>;
  const p = q.data;
  return (
    <>
      <div className="flex gap-4 border-b border-border p-4">
        <Avatar name={p.display_name} src={mediaUrl(p.avatar_url)} size={72} />
        <div className="min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-3"><h2 className="text-lg font-bold text-ink">{p.display_name}</h2>{me.data?.profile?.username !== p.username && <FollowButton key={`${p.username}-${p.is_following}`} kind="user" id={p.username} initial={p.is_following} />}</div>
          <p className="text-sm text-ink-3">@{p.username}</p>
          {p.bio && <p className="whitespace-pre-wrap break-words pt-1 text-[15px] text-ink">{p.bio}</p>}
          <p className="flex flex-wrap gap-x-4 gap-y-1 pt-1 text-sm text-ink-3">
            {p.area && <span className="inline-flex items-center gap-1"><MapPin aria-hidden className="h-3.5 w-3.5" />{p.area}</span>}
            <span className="inline-flex items-center gap-1"><CalendarDays aria-hidden className="h-3.5 w-3.5" />Joined {new Date(p.joined_at).toLocaleDateString("en-IN", { month: "long", year: "numeric" })}</span>
            <span>{p.post_count} {p.post_count === 1 ? "post" : "posts"}</span>
            <span>{p.follower_count} {p.follower_count === 1 ? "follower" : "followers"}</span>
            <span>{p.following_count} following</span>
          </p>
        </div>
      </div>
      <UserPosts username={username} />
    </>
  );
}
