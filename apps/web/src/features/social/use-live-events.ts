"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { API_URL, api } from "@/lib/api";
import { useAuth } from "@/stores/auth";

const WS_URL = `${API_URL.replace(/^http/, "ws")}/api/v1/ws`;

/**
 * Keeps one WebSocket open while signed in. Events are only pointers ("something new"): the page then refetches through the
 * normal API, so permissions are always checked there. If the socket is down the pages still work; the unread count falls
 * back to a slow poll.
 */
export function useLiveEvents(): boolean {
  const qc = useQueryClient();
  const token = useAuth((s) => s.accessToken);
  const authed = useAuth((s) => s.status === "authenticated");
  const [live, setLive] = useState(false);

  useEffect(() => {
    if (!authed || typeof WebSocket === "undefined") return;
    let ws: WebSocket | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let stopped = false;
    let delay = 1000;

    const connect = async () => {
      const { data } = await api.POST("/api/v1/ws/ticket");
      if (stopped) return;
      if (!data) return retry();
      ws = new WebSocket(`${WS_URL}?ticket=${encodeURIComponent(data.ticket)}`);
      ws.onopen = () => {
        delay = 1000;
        setLive(true);
        void qc.invalidateQueries({ queryKey: ["unread"] }); // catch up on anything missed while offline
      };
      ws.onmessage = (e) => {
        try {
          const msg = JSON.parse(String(e.data)) as { type: string };
          if (msg.type === "notification") {
            void qc.invalidateQueries({ queryKey: ["unread"] });
            void qc.invalidateQueries({ queryKey: ["notifications"] });
          } else if (msg.type === "trending") {
            void qc.invalidateQueries({ queryKey: ["trending"] });
          }
        } catch {
          /* ignore malformed frames */
        }
      };
      ws.onclose = () => {
        setLive(false);
        if (!stopped) retry();
      };
    };
    const retry = () => {
      timer = setTimeout(() => void connect(), delay * (0.75 + Math.random() * 0.5));
      delay = Math.min(delay * 2, 30_000);
    };
    void connect();
    return () => {
      stopped = true;
      clearTimeout(timer);
      ws?.close();
      setLive(false);
    };
  }, [authed, token === null, qc]); // eslint-disable-line react-hooks/exhaustive-deps

  return live;
}

/** Unread notification count; live over the socket, polled once a minute when the socket is down. */
export function useUnreadCount(live: boolean): number {
  const authed = useAuth((s) => s.status === "authenticated");
  const q = useQuery({
    queryKey: ["unread"],
    enabled: authed,
    refetchInterval: live ? false : 60_000,
    queryFn: async () => {
      const { data } = await api.GET("/api/v1/notifications/unread-count");
      return data?.count ?? 0;
    },
  });
  return q.data ?? 0;
}
