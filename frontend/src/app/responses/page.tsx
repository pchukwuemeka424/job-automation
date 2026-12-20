"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowUpRight,
  Calendar,
  CheckCircle2,
  FileText,
  Inbox,
  Link2,
  Loader2,
  Mail,
  MailOpen,
  RefreshCw,
  Search,
  ShieldCheck,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ErrorBanner } from "@/components/ui";
import { activityApi, applicationsApi } from "@/lib/api";
import { useLiveRefresh } from "@/lib/useLiveRefresh";
import { cn, formatDate } from "@/lib/utils";

type AppItem = {
  id: string;
  job_id: string;
  provider: string;
  employer_name: string;
  job_title: string;
  status: string;
  application_url?: string;
  submission_confirmation?: string;
  external_application_ref?: string;
  submitted_at?: string;
  updated_at: string;
  created_at: string;
};

type NotificationItem = {
  id: string;
  type: string;
  title: string;
  message: string;
  read: boolean;
  link?: string;
  created_at: string;
};

type EmailFilter = "all" | "interview" | "confirmation" | "other" | "unread";

const FILTERS: { id: EmailFilter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "interview", label: "Interviews" },
  { id: "confirmation", label: "Confirmations" },
  { id: "other", label: "Other" },
  { id: "unread", label: "Unread" },
];

function companyInitials(name: string) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() || "")
    .join("");
}

function emailKind(type: string) {
  const t = type.toLowerCase();
  if (t.includes("interview")) {
    return {
      id: "interview" as const,
      label: "Interview invite",
      soft: "bg-[#eef6ff] text-[#175cd3]",
      bar: "bg-[#175cd3]",
      icon: Calendar,
    };
  }
  if (t.includes("confirm")) {
    return {
      id: "confirmation" as const,
      label: "Confirmation",
      soft: "bg-[#eff4ff] text-[#2557e6]",
      bar: "bg-[#2557e6]",
      icon: CheckCircle2,
    };
  }
  return {
    id: "other" as const,
    label: "Employer email",
    soft: "bg-[#f4f6f8] text-ink-secondary",
    bar: "bg-ink-muted",
    icon: Mail,
  };
}

function providerLabel(provider?: string) {
  if (!provider) return null;
  const p = provider.toLowerCase();
  if (p === "adzuna") return "Adzuna";
  return provider.charAt(0).toUpperCase() + provider.slice(1);
}

export default function ResponsesPage() {
  const [apps, setApps] = useState<AppItem[]>([]);
  const [emails, setEmails] = useState<NotificationItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<EmailFilter>("all");

  async function load(silent = false) {
    if (!silent) {
      setLoading(true);
      setError("");
    }
    try {
      const [appsData, notesData] = await Promise.all([
        applicationsApi.list({
          status: "EMPLOYER_RESPONSE_RECEIVED",
          page_size: 100,
        }) as Promise<{ items: AppItem[]; total: number }>,
        activityApi.notifications() as Promise<{ items: NotificationItem[] }>,
      ]);
      const nextApps = appsData.items || [];
      const nextEmails = (notesData.items || []).filter((n) =>
        (n.type || "").startsWith("email_")
      );
      setApps(nextApps);
      setEmails(nextEmails);
      setSelectedId((prev) => {
        if (prev && nextEmails.some((e) => e.id === prev)) return prev;
        return nextEmails[0]?.id || null;
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load responses");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  useLiveRefresh(() => load(true), { intervalMs: 5000 });

  const stats = useMemo(() => {
    const interviews = emails.filter((e) =>
      e.type.toLowerCase().includes("interview")
    ).length;
    const confirmations = emails.filter((e) =>
      e.type.toLowerCase().includes("confirm")
    ).length;
    const unread = emails.filter((e) => !e.read).length;
    return {
      responses: apps.length,
      interviews,
      confirmations,
      unread,
      inbox: emails.length,
    };
  }, [apps, emails]);

  const filteredEmails = useMemo(() => {
    const query = q.trim().toLowerCase();
    return emails.filter((e) => {
      const kind = emailKind(e.type).id;
      if (filter === "unread" && e.read) return false;
      if (filter !== "all" && filter !== "unread" && kind !== filter) return false;
      if (!query) return true;
      return `${e.title} ${e.message} ${e.type}`.toLowerCase().includes(query);
    });
  }, [emails, q, filter]);

  useEffect(() => {
    if (!filteredEmails.length) {
      setSelectedId(null);
      return;
    }
    if (!selectedId || !filteredEmails.some((e) => e.id === selectedId)) {
      setSelectedId(filteredEmails[0].id);
    }
  }, [filteredEmails, selectedId]);

  const selected = filteredEmails.find((e) => e.id === selectedId) || null;

  const linkedApp = useMemo(() => {
    if (!selected) return null;
    const hay = `${selected.title} ${selected.message}`.toLowerCase();
    return (
      apps.find(
        (a) =>
          hay.includes(a.employer_name.toLowerCase()) ||
          hay.includes(a.job_title.toLowerCase().split(",")[0].toLowerCase())
      ) ||
      apps[0] ||
      null
    );
  }, [selected, apps]);

  return (
    <AppShell>
      <div className="relative">

        <div className="relative space-y-6">
          <div className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
            <div className="max-w-2xl">
              <h1 className="text-[26px] font-semibold leading-tight tracking-[-0.02em] text-slate-900">
                Employer Responses
              </h1>
              <p className="mt-1 max-w-xl text-[14px] leading-relaxed text-slate-500">
                Classified emails from your connected Gmail inbox. CareerOS never
                sends replies — you stay in control of every conversation.
              </p>
            </div>

            <div className="flex items-center gap-2 self-start lg:self-auto">
              <Link
                href="/integrations"
                className="inline-flex h-10 items-center gap-2 rounded-xl border border-line bg-white px-3.5 text-[13px] font-semibold text-slate-900 shadow-tile transition hover:bg-[#f8f9fb]"
              >
                <Link2 className="h-3.5 w-3.5 text-ink-muted" />
                Integrations
              </Link>
              <button
                type="button"
                onClick={() => load()}
                disabled={loading}
                className="inline-flex h-10 items-center gap-2 rounded-xl border border-line bg-white px-3.5 text-[13px] font-semibold text-slate-900 shadow-tile transition hover:bg-[#f8f9fb] disabled:opacity-50"
              >
                <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} />
                Refresh
              </button>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {[
              {
                label: "Classified emails",
                value: stats.inbox,
                hint: "From monitored inbox",
              },
              {
                label: "Interview invites",
                value: stats.interviews,
                hint: "Worth scheduling soon",
              },
              {
                label: "Confirmations",
                value: stats.confirmations,
                hint: "Receipt acknowledged",
              },
              {
                label: "Apps with replies",
                value: stats.responses,
                hint: "Response status set",
              },
            ].map((s) => (
              <div
                key={s.label}
                className={cn(
                  "relative overflow-hidden rounded-2xl border border-line bg-white p-4 shadow-tile"
                )}
              >
                <p className="text-[12px] font-medium text-ink-muted">{s.label}</p>
                <p className="mt-2 text-[2rem] font-semibold tabular-nums tracking-tight text-slate-900">
                  {s.value}
                </p>
                <p className="mt-1 text-[12px] text-ink-muted">{s.hint}</p>
              </div>
            ))}
          </div>

          <ErrorBanner message={error} />

          <div className="rounded-2xl border border-[#dbe6fe] bg-[#f5f8ff] px-4 py-3.5 sm:px-5">
            <div className="flex items-start gap-3">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white text-[#2557e6] shadow-sm ring-1 ring-[#dbe6fe]">
                <ShieldCheck className="h-4 w-4" />
              </div>
              <div>
                <p className="text-[13px] font-semibold text-slate-900">
                  Replies stay manual
                </p>
                <p className="mt-0.5 text-[13px] leading-relaxed text-ink-secondary">
                  CareerOS classifies inbound employer mail for triage. It never drafts
                  or sends a response on your behalf.
                </p>
              </div>
            </div>
          </div>

          <div className="flex flex-col gap-3 rounded-2xl border border-line bg-white p-2.5 shadow-tile sm:flex-row sm:items-center sm:justify-between">
            <div className="flex flex-wrap items-center gap-1 rounded-xl bg-[#f4f6f8] p-1">
              {FILTERS.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => setFilter(f.id)}
                  className={cn(
                    "rounded-lg px-3.5 py-2 text-[12px] font-semibold transition",
                    filter === f.id
                      ? "bg-[#2557e6] text-white shadow-sm"
                      : "text-ink-secondary hover:text-slate-900"
                  )}
                >
                  {f.label}
                </button>
              ))}
            </div>
            <div className="relative min-w-0 flex-1 sm:max-w-sm">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-muted" />
              <input
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Filter by subject or employer"
                className="h-10 w-full rounded-xl border border-line bg-[#fafbfc] pl-9 pr-3 text-[13px] text-slate-900 placeholder:text-ink-muted focus:border-[#2557e6]/40 focus:bg-white focus:outline-none"
              />
            </div>
          </div>

          {loading && !emails.length && !apps.length ? (
            <div className="flex h-80 flex-col items-center justify-center gap-3 rounded-2xl border border-line bg-white text-[14px] text-ink-muted shadow-tile">
              <Loader2 className="h-5 w-5 animate-spin" />
              Loading inbox…
            </div>
          ) : !emails.length && !apps.length ? (
            <div className="rounded-2xl border border-line bg-white px-6 py-20 text-center shadow-tile">
              <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-[#eef6ff] text-[#175cd3]">
                <Inbox className="h-6 w-6" />
              </div>
              <p className="mt-5 text-2xl font-semibold text-slate-900">
                No employer mail yet
              </p>
              <p className="mx-auto mt-3 max-w-md text-[14px] leading-relaxed text-ink-secondary">
                Connect Gmail under Integrations to monitor confirmation and reply emails
                against your applications.
              </p>
              <div className="mt-8 flex flex-wrap items-center justify-center gap-2">
                <Link
                  href="/integrations"
                  className="inline-flex h-11 items-center gap-2 rounded-xl bg-[#2557e6] px-5 text-[13px] font-semibold text-white transition hover:bg-[#1d46cc]"
                >
                  <Link2 className="h-3.5 w-3.5" />
                  Connect Gmail
                </Link>
                <Link
                  href="/applications"
                  className="inline-flex h-11 items-center gap-2 rounded-xl border border-line bg-white px-4 text-[13px] font-semibold text-slate-900"
                >
                  <FileText className="h-3.5 w-3.5" />
                  Applications
                </Link>
              </div>
            </div>
          ) : !filteredEmails.length ? (
            <div className="grid gap-4 lg:grid-cols-[minmax(320px,0.92fr)_minmax(0,1.28fr)]">
              <div className="rounded-2xl border border-line bg-white px-6 py-16 text-center text-[14px] text-ink-muted shadow-tile">
                No emails match this filter.
              </div>
              <AppsPanel apps={apps} />
            </div>
          ) : (
            <div className="grid gap-4 lg:grid-cols-[minmax(320px,0.92fr)_minmax(0,1.28fr)]">
              <div className="overflow-hidden rounded-2xl border border-line bg-white shadow-tile">
                <div className="flex items-center justify-between border-b border-[#eef0f3] px-4 py-3.5">
                  <div>
                    <p className="text-[13px] font-semibold text-slate-900">
                      {filteredEmails.length} email
                      {filteredEmails.length === 1 ? "" : "s"}
                    </p>
                    <p className="mt-0.5 text-[11px] text-ink-muted">
                      Newest classified first
                    </p>
                  </div>
                  <MailOpen className="h-4 w-4 text-ink-muted" />
                </div>
                <ul className="max-h-[68vh] divide-y divide-[#eef0f3] overflow-y-auto">
                  {filteredEmails.map((email) => {
                    const active = selected?.id === email.id;
                    const kind = emailKind(email.type);
                    const Icon = kind.icon;
                    return (
                      <li key={email.id}>
                        <button
                          type="button"
                          onClick={() => setSelectedId(email.id)}
                          className={cn(
                            "relative w-full px-4 py-4 text-left transition",
                            active ? "bg-[#f3f7fc]" : "hover:bg-[#fafbfc]"
                          )}
                        >
                          {active && (
                            <span
                              className={cn(
                                "absolute inset-y-3 left-0 w-[3px] rounded-r-full",
                                kind.bar
                              )}
                            />
                          )}
                          <div className="flex items-start gap-3">
                            <div
                              className={cn(
                                "flex h-10 w-10 shrink-0 items-center justify-center rounded-xl",
                                active
                                  ? "bg-[#2557e6] text-white"
                                  : "bg-[#f0f2f5] text-slate-900"
                              )}
                            >
                              <Icon className="h-4 w-4" />
                            </div>
                            <div className="min-w-0 flex-1">
                              <div className="flex items-start justify-between gap-2">
                                <p className="truncate text-[13px] font-semibold tracking-tight text-slate-900">
                                  {email.title}
                                </p>
                                {!email.read && (
                                  <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-[#175cd3]" />
                                )}
                              </div>
                              <p className="mt-0.5 line-clamp-2 text-[12px] leading-relaxed text-ink-secondary">
                                {email.message}
                              </p>
                              <div className="mt-2.5 flex flex-wrap items-center gap-2">
                                <span
                                  className={cn(
                                    "inline-flex items-center rounded-md px-2 py-0.5 text-[11px] font-medium",
                                    kind.soft
                                  )}
                                >
                                  {kind.label}
                                </span>
                                <span className="text-[11px] text-ink-muted">
                                  {formatDate(email.created_at)}
                                </span>
                              </div>
                            </div>
                          </div>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </div>

              <div className="space-y-4">
                <div className="rounded-2xl border border-line bg-white shadow-[0_8px_30px_rgba(16,23,33,0.04)]">
                  {selected ? (
                    <div>
                      <div className="border-b border-[#eef0f3] px-6 py-5">
                        {(() => {
                          const kind = emailKind(selected.type);
                          const Icon = kind.icon;
                          return (
                            <>
                              <div className="flex flex-wrap items-center gap-2">
                                <span
                                  className={cn(
                                    "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[11px] font-semibold",
                                    kind.soft
                                  )}
                                >
                                  <Icon className="h-3 w-3" />
                                  {kind.label}
                                </span>
                                <span className="rounded-md bg-[#f4f6f8] px-2.5 py-1 text-[11px] font-medium text-ink-secondary">
                                  {selected.read ? "Read" : "Unread"}
                                </span>
                              </div>
                              <h2 className="mt-4 text-[1.55rem] font-semibold leading-snug tracking-tight text-slate-900">
                                {selected.title}
                              </h2>
                              <p className="mt-3 rounded-xl bg-[#f7f8fa] px-4 py-3 text-[14px] leading-relaxed text-ink-secondary">
                                {selected.message}
                              </p>
                            </>
                          );
                        })()}
                      </div>

                      <div className="space-y-5 px-6 py-5">
                        <div className="grid gap-4 sm:grid-cols-2">
                          <div className="rounded-xl border border-[#e8eaee] bg-[#fafbfc] px-4 py-3">
                            <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                              Received
                            </p>
                            <p className="mt-1.5 text-[13px] font-medium text-slate-900">
                              {formatDate(selected.created_at)}
                            </p>
                          </div>
                          <div className="rounded-xl border border-[#e8eaee] bg-[#fafbfc] px-4 py-3">
                            <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                              Classification
                            </p>
                            <p className="mt-1.5 text-[13px] font-medium capitalize text-slate-900">
                              {selected.type.replace(/^email_/, "").replace(/_/g, " ")}
                            </p>
                          </div>
                        </div>

                        {linkedApp && (
                          <div>
                            <p className="mb-2.5 text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                              Linked application
                            </p>
                            <div className="rounded-xl border border-line bg-white p-4">
                              <div className="flex items-start gap-3">
                                <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[#0c1222] text-[11px] font-bold text-white">
                                  {companyInitials(linkedApp.employer_name)}
                                </div>
                                <div className="min-w-0 flex-1">
                                  <p className="text-[14px] font-semibold text-slate-900">
                                    {linkedApp.job_title}
                                  </p>
                                  <p className="mt-0.5 text-[13px] text-ink-secondary">
                                    {linkedApp.employer_name}
                                    {providerLabel(linkedApp.provider)
                                      ? ` · ${providerLabel(linkedApp.provider)}`
                                      : ""}
                                  </p>
                                  <div className="mt-3 flex flex-wrap gap-3 text-[12px] text-ink-muted">
                                    {linkedApp.submission_confirmation && (
                                      <span>
                                        Conf: {linkedApp.submission_confirmation}
                                      </span>
                                    )}
                                    {linkedApp.submitted_at && (
                                      <span>
                                        Submitted {formatDate(linkedApp.submitted_at)}
                                      </span>
                                    )}
                                  </div>
                                </div>
                              </div>
                              <div className="mt-4 flex flex-wrap gap-2">
                                <Link
                                  href="/applications"
                                  className="inline-flex h-10 items-center gap-2 rounded-xl bg-[#2557e6] px-4 text-[13px] font-semibold text-white transition hover:bg-[#1d46cc]"
                                >
                                  <FileText className="h-3.5 w-3.5" />
                                  Open applications
                                </Link>
                                {linkedApp.application_url && (
                                  <a
                                    href={linkedApp.application_url}
                                    target="_blank"
                                    rel="noreferrer"
                                    className="inline-flex h-10 items-center gap-1.5 rounded-xl border border-line bg-white px-4 text-[13px] font-semibold text-slate-900"
                                  >
                                    Employer portal
                                    <ArrowUpRight className="h-3.5 w-3.5" />
                                  </a>
                                )}
                              </div>
                            </div>
                          </div>
                        )}
                      </div>

                      <div className="border-t border-[#eef0f3] bg-[#fafbfc] px-6 py-4 text-[12px] text-ink-muted">
                        Classified from connected Gmail · No automatic reply drafted
                      </div>
                    </div>
                  ) : (
                    <p className="px-6 py-20 text-center text-[14px] text-ink-muted">
                      Select an email to inspect.
                    </p>
                  )}
                </div>

                <AppsPanel apps={apps} />
              </div>
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}

function AppsPanel({ apps }: { apps: AppItem[] }) {
  return (
    <div className="overflow-hidden rounded-2xl border border-line bg-white shadow-tile">
      <div className="border-b border-[#eef0f3] px-4 py-3.5">
        <p className="text-[13px] font-semibold text-slate-900">
          Applications with responses
        </p>
        <p className="mt-0.5 text-[11px] text-ink-muted">
          Status marked after inbound employer mail
        </p>
      </div>
      {!apps.length ? (
        <p className="px-4 py-10 text-center text-[13px] text-ink-muted">
          No applications marked with an employer response yet.
        </p>
      ) : (
        <ul className="divide-y divide-[#eef0f3]">
          {apps.map((app) => (
            <li key={app.id} className="flex items-start gap-3 px-4 py-3.5">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#f0f2f5] text-[11px] font-bold text-slate-900">
                {companyInitials(app.employer_name)}
              </div>
              <div className="min-w-0 flex-1">
                <p className="truncate text-[13px] font-semibold text-slate-900">
                  {app.job_title}
                </p>
                <p className="mt-0.5 truncate text-[12px] text-ink-secondary">
                  {app.employer_name}
                  {providerLabel(app.provider) ? ` · ${providerLabel(app.provider)}` : ""}
                </p>
                <p className="mt-2 text-[11px] text-ink-muted">
                  Updated {formatDate(app.updated_at)}
                </p>
              </div>
              <span className="shrink-0 rounded-md bg-[#eff4ff] px-2 py-0.5 text-[10px] font-semibold text-[#2557e6]">
                Response
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
