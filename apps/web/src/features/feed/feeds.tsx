"use client";

import { api } from "@/lib/api";
import { useAuth } from "@/stores/auth";
import { FeedList, throwIfError } from "./feed-list";

const LIMIT = 20;

export function ExploreFeed() {
  return (
    <FeedList
      queryKey={["feed", "explore"]}
      empty="Public posts from across India will appear here."
      fetchPage={async (cursor) => throwIfError(await api.GET("/api/v1/feed/explore", { params: { query: { cursor, limit: LIMIT } } }))}
    />
  );
}

export function HomeFeed() {
  return (
    <FeedList
      queryKey={["feed", "home"]}
      empty="Nothing in your district yet. Write the first post."
      fetchPage={async (cursor) => throwIfError(await api.GET("/api/v1/feed/home", { params: { query: { cursor, limit: LIMIT } } }))}
    />
  );
}

export function FollowingFeed() {
  return (
    <FeedList
      queryKey={["feed", "following"]}
      empty="Follow people, places, offices or hashtags and their posts will show up here, newest first."
      fetchPage={async (cursor) => throwIfError(await api.GET("/api/v1/feed/following", { params: { query: { cursor, limit: LIMIT } } }))}
    />
  );
}

export function LocationFeed({ locationId }: { locationId: string }) {
  return (
    <FeedList
      queryKey={["feed", "location", locationId]}
      empty="No posts from this area yet."
      fetchPage={async (cursor) =>
        throwIfError(await api.GET("/api/v1/feed/location/{location_id}", { params: { path: { location_id: locationId }, query: { cursor, limit: LIMIT } } }))
      }
    />
  );
}

export function UserPosts({ username }: { username: string }) {
  const token = useAuth((s) => s.accessToken); // the author sees their private posts too
  return (
    <FeedList
      queryKey={["feed", "user", username, Boolean(token)]}
      empty="No posts yet."
      fetchPage={async (cursor) =>
        throwIfError(await api.GET("/api/v1/users/{username}/posts", { params: { path: { username }, query: { cursor, limit: LIMIT } } }))
      }
    />
  );
}
