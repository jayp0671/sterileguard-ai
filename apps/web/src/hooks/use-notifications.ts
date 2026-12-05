"use client";

import type { components } from "@sg/contracts";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { accessToken } from "./use-me";

export type NotificationList = components["schemas"]["NotificationList"];
export type NotificationItem = components["schemas"]["NotificationOut"];
export type NotificationPrefs = components["schemas"]["NotificationPrefs"];

/** Polls every 60 seconds (SG-32 Part D): cheap, free-tier friendly, no Realtime channel. */
export const NOTIFICATIONS_POLL_MS = 60_000;

export function useNotifications(limit = 20) {
  return useQuery({
    queryKey: ["notifications", limit],
    queryFn: async (): Promise<NotificationList> => {
      const { data } = await api(accessToken).GET("/v1/notifications", {
        params: { query: { limit } },
      });
      if (!data) throw new Error("empty /v1/notifications response");
      return data;
    },
    refetchInterval: NOTIFICATIONS_POLL_MS,
    refetchIntervalInBackground: false,
    staleTime: 30_000,
  });
}

export function useMarkRead() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (body: { ids?: string[]; all?: boolean }) => {
      const { data } = await api(accessToken).POST("/v1/notifications/read", {
        body: { ids: body.ids ?? [], all: body.all ?? false },
      });
      return data;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }),
  });
}

export function useNotificationPrefs() {
  return useQuery({
    queryKey: ["notification-prefs"],
    queryFn: async (): Promise<NotificationPrefs> => {
      const { data } = await api(accessToken).GET("/v1/me/notification-prefs");
      if (!data) throw new Error("empty preferences response");
      return data;
    },
  });
}

export function useSaveNotificationPrefs() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (body: NotificationPrefs) => {
      const { data } = await api(accessToken).PUT("/v1/me/notification-prefs", { body });
      if (!data) throw new Error("preferences not saved");
      return data;
    },
    onSuccess: (data) => qc.setQueryData(["notification-prefs"], data),
  });
}
