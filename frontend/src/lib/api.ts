const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8001";

export class ApiError extends Error {
  status: number;
  code: string;
  constructor(status: number, message: string, code = "error") {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export async function api<T = unknown>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_URL}${path}`, { ...options, headers });
  if (res.status === 204) return undefined as T;

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data?.detail;
    const message =
      typeof detail === "string"
        ? detail
        : detail?.message || data?.message || res.statusText;
    const code = detail?.code || "error";
    throw new ApiError(res.status, message, code);
  }
  return data as T;
}

export const profileApi = {
  get: () => api("/api/v1/profile"),
  update: (body: unknown) =>
    api("/api/v1/profile", { method: "PATCH", body: JSON.stringify(body) }),
  uploadCv: async (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return api("/api/v1/profile/upload-cv", { method: "POST", body: form });
  },
};

export const preferencesApi = {
  get: () => api("/api/v1/preferences"),
  update: (body: unknown) =>
    api("/api/v1/preferences", { method: "PUT", body: JSON.stringify(body) }),
  suggestedRoles: () => api("/api/v1/preferences/suggested-roles"),
};

export const autopilotApi = {
  status: () => api("/api/v1/autopilot/status"),
  start: () => api("/api/v1/autopilot/start", { method: "POST" }),
  pause: () => api("/api/v1/autopilot/pause", { method: "POST" }),
  resume: () => api("/api/v1/autopilot/resume", { method: "POST" }),
  stop: () => api("/api/v1/autopilot/stop", { method: "POST" }),
  updateSettings: (body: unknown) =>
    api("/api/v1/autopilot/settings", { method: "PATCH", body: JSON.stringify(body) }),
};

export const pipelineApi = {
  workflow: () => api("/api/v1/pipeline/workflow"),
  saveWorkflow: (body: unknown) =>
    api("/api/v1/pipeline/workflow", { method: "PUT", body: JSON.stringify(body) }),
  runtime: () => api("/api/v1/pipeline/runtime"),
  nodeTasks: (nodeId: string, limit = 20) =>
    api(`/api/v1/pipeline/nodes/${nodeId}/tasks?limit=${limit}`),
  runNow: () => api("/api/v1/pipeline/run", { method: "POST" }),
};

export const jobsApi = {
  list: (params?: {
    page?: number;
    q?: string;
    provider?: string;
    page_size?: number;
    sponsorship?: "offered" | "not_offered" | "unknown";
  }) => {
    const sp = new URLSearchParams();
    if (params?.page) sp.set("page", String(params.page));
    if (params?.page_size) sp.set("page_size", String(params.page_size));
    if (params?.q) sp.set("q", params.q);
    if (params?.provider) sp.set("provider", params.provider);
    if (params?.sponsorship) sp.set("sponsorship", params.sponsorship);
    const qs = sp.toString();
    return api(`/api/v1/jobs${qs ? `?${qs}` : ""}`);
  },
  get: (id: string) => api(`/api/v1/jobs/${id}`),
  matches: (params?: {
    page?: number;
    page_size?: number;
    recommendation?: string;
  }) => {
    const sp = new URLSearchParams();
    if (params?.page) sp.set("page", String(params.page));
    if (params?.page_size) sp.set("page_size", String(params.page_size));
    if (params?.recommendation) sp.set("recommendation", params.recommendation);
    return api(`/api/v1/jobs/matches?${sp}`);
  },
  reject: (id: string) => api(`/api/v1/jobs/${id}/reject`, { method: "POST" }),
  prepareMatch: (matchId: string) =>
    api(`/api/v1/jobs/matches/${matchId}/prepare`, { method: "POST" }),
};

export const applicationsApi = {
  list: (params?: {
    page?: number;
    page_size?: number;
    status?: string;
    review_queue?: boolean;
  }) => {
    const sp = new URLSearchParams();
    if (params?.page) sp.set("page", String(params.page));
    if (params?.page_size) sp.set("page_size", String(params.page_size));
    if (params?.status) sp.set("status", params.status);
    if (params?.review_queue) sp.set("review_queue", "true");
    return api(`/api/v1/applications?${sp}`);
  },
  get: (id: string) => api(`/api/v1/applications/${id}`),
  events: (id: string) => api(`/api/v1/applications/${id}/events`),
  approve: (id: string, body?: { answers?: Record<string, unknown>; notes?: string }) =>
    api(`/api/v1/applications/${id}/approve`, {
      method: "POST",
      body: JSON.stringify(body || {}),
    }),
  submit: (id: string) =>
    api(`/api/v1/applications/${id}/submit`, { method: "POST" }),
  markSubmitted: (id: string, body?: { reference?: string; note?: string }) =>
    api(`/api/v1/applications/${id}/mark-submitted`, {
      method: "POST",
      body: JSON.stringify(body || {}),
    }),
  documentUrl: (id: string, docType: "cv" | "cover_letter") =>
    `${API_URL}/api/v1/applications/${id}/documents/${docType}`,
};

export const activityApi = {
  activity: () => api("/api/v1/activity"),
  notifications: () => api("/api/v1/notifications"),
  analytics: () => api("/api/v1/analytics"),
};

export const integrationsApi = {
  list: () => api("/api/v1/integrations"),
  health: () => api("/api/v1/integrations/health"),
  connectEmail: () =>
    api<{ authorization_url: string }>("/api/v1/integrations/email/connect", {
      method: "POST",
    }),
  disconnectEmail: () =>
    api("/api/v1/integrations/email/disconnect", { method: "DELETE" }),
  connectTelegram: (body: { chat_id: string; username?: string; bot_token?: string }) =>
    api("/api/v1/integrations/telegram/connect", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  detectTelegram: (body: { bot_token?: string }) =>
    api<{
      bot_username: string;
      chats: Array<{ chat_id: string; username: string; name: string; type: string }>;
    }>("/api/v1/integrations/telegram/detect", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  testTelegram: () =>
    api("/api/v1/integrations/telegram/test", { method: "POST" }),
  disconnectTelegram: () =>
    api("/api/v1/integrations/telegram/disconnect", { method: "DELETE" }),
};

export const accountApi = {
  me: () =>
    api<{ id: string; email: string; full_name: string }>("/api/v1/account/me"),
};
