"use client";

import { useCallback, useEffect, useState } from "react";
import { accountApi, activityApi } from "./api";
import { useLiveRefresh } from "./useLiveRefresh";

export type WorkspaceInfo = {
  name: string;
  email: string;
  reviewCount: number;
};

let cached: WorkspaceInfo | null = null;
const listeners = new Set<(info: WorkspaceInfo) => void>();

async function fetchWorkspace(): Promise<WorkspaceInfo> {
  const [me, analytics] = await Promise.all([
    accountApi.me().catch(() => null),
    activityApi.analytics().catch(() => null) as Promise<{
      applications_awaiting_review?: number;
    } | null>,
  ]);
  const info: WorkspaceInfo = {
    name: me?.full_name || cached?.name || "",
    email: me?.email || cached?.email || "",
    reviewCount: analytics?.applications_awaiting_review ?? cached?.reviewCount ?? 0,
  };
  cached = info;
  listeners.forEach((fn) => fn(info));
  return info;
}

export function initials(name: string, email = "") {
  const source = name.trim() || email.split("@")[0] || "";
  const parts = source.split(/[\s._-]+/).filter(Boolean);
  if (!parts.length) return "··";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

export function firstName(name: string) {
  return name.trim().split(/\s+/)[0] || "";
}

export function shortName(name: string) {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length < 2) return parts[0] || "";
  return `${parts[0]} ${parts[parts.length - 1][0]}.`;
}

/** Only one mounted consumer (the sidebar) should pass `live` to avoid duplicate polling. */
export function useWorkspace({ live = false }: { live?: boolean } = {}) {
  const [info, setInfo] = useState<WorkspaceInfo | null>(cached);

  useEffect(() => {
    listeners.add(setInfo);
    if (!cached) void fetchWorkspace().catch(() => undefined);
    return () => {
      listeners.delete(setInfo);
    };
  }, []);

  const refresh = useCallback(() => fetchWorkspace(), []);
  useLiveRefresh(refresh, { intervalMs: 30000, enabled: live });

  return info;
}
