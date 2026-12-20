"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  CircleAlert,
  ClipboardList,
  Clock3,
  ExternalLink,
  FileCheck2,
  FileText,
  FolderOpen,
  Hash,
  Inbox,
  KeyRound,
  Loader2,
  MailCheck,
  RefreshCw,
  Search,
  Send,
  ShieldAlert,
  X,
  XCircle,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ErrorBanner } from "@/components/ui";
import { applicationsApi } from "@/lib/api";
import { useLiveRefresh } from "@/lib/useLiveRefresh";
import { cn, formatDate, formatStatusLabel } from "@/lib/utils";

type AppItem = {
  id: string;
  job_id: string;
  provider: string;
  employer_name: string;
  job_title: string;
  status: string;
  tailored_cv_document_id?: string;
  cover_letter_document_id?: string;
  application_answers: Record<string, unknown>;
  sensitive_questions_pending: string[];
  external_application_ref?: string;
  submission_confirmation?: string;
  application_url: string;
  requires_external_completion: boolean;
  intervention_reason: string;
  error_message: string;
  submitted_at?: string;
  approved_at?: string;
  created_at: string;
  updated_at: string;
};

type AppEvent = {
  id: string;
  event_type: string;
  description: string;
  timestamp: string;
};

type StatusFilter =
  | "all"
  | "READY_FOR_REVIEW"
  | "SUBMITTED"
  | "CONFIRMATION_PENDING"
  | "SUBMISSION_FAILED"
  | "AWAITING_HUMAN_INTERVENTION"
  | "PREPARING";

const STATUS_FILTERS: {
  id: StatusFilter;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}[] = [
  { id: "all", label: "All", icon: FolderOpen },
  { id: "READY_FOR_REVIEW", label: "Ready", icon: FileCheck2 },
  { id: "SUBMITTED", label: "Submitted", icon: Send },
  { id: "CONFIRMATION_PENDING", label: "Pending", icon: Clock3 },
  { id: "AWAITING_HUMAN_INTERVENTION", label: "Needs you", icon: CircleAlert },
  { id: "SUBMISSION_FAILED", label: "Failed", icon: XCircle },
];

function statusTone(status: string) {
  const s = status.toUpperCase();
  if (s === "SUBMITTED" || s === "EMPLOYER_RESPONSE_RECEIVED") {
    return "bg-emerald-50 text-emerald-700";
  }
  if (s === "READY_FOR_REVIEW" || s === "CONFIRMATION_PENDING") {
    return "bg-[#fff4e5] text-[#b45309]";
  }
  if (
    s === "AWAITING_HUMAN_INTERVENTION" ||
    s === "AWAITING_CREDENTIALS" ||
    s === "SUBMISSION_FAILED"
  ) {
    return "bg-[#fdecec] text-[#b42318]";
  }
  if (s === "PREPARING" || s === "SUBMITTING" || s === "MATCHED") {
    return "bg-[#e8f3ff] text-[#175cd3]";
  }
  return "bg-[#f4f6f8] text-ink-secondary";
}

function StatusIcon({ status, className }: { status: string; className?: string }) {
  const s = status.toUpperCase();
  const cls = cn("h-3.5 w-3.5", className);
  if (s === "SUBMITTED" || s === "EMPLOYER_RESPONSE_RECEIVED") {
    return <CheckCircle2 className={cls} />;
  }
  if (s === "READY_FOR_REVIEW") return <FileCheck2 className={cls} />;
  if (s === "CONFIRMATION_PENDING") return <Clock3 className={cls} />;
  if (s === "AWAITING_CREDENTIALS") return <KeyRound className={cls} />;
  if (s === "AWAITING_HUMAN_INTERVENTION") return <CircleAlert className={cls} />;
  if (s === "SUBMISSION_FAILED") return <XCircle className={cls} />;
  if (s === "PREPARING" || s === "SUBMITTING") return <Loader2 className={cn(cls, "animate-spin")} />;
  return <ClipboardList className={cls} />;
}

function eventIcon(eventType: string) {
  const t = eventType.toLowerCase();
  if (t.includes("submit")) return Send;
  if (t.includes("approv")) return CheckCircle2;
  if (t.includes("fail") || t.includes("error")) return XCircle;
  if (t.includes("credential")) return KeyRound;
  if (t.includes("intervention") || t.includes("warning")) return AlertTriangle;
  if (t.includes("confirm") || t.includes("response")) return MailCheck;
  if (t.includes("prepar") || t.includes("document")) return FileText;
  return Clock3;
}

function canApprove(status: string) {
  return [
    "READY_FOR_REVIEW",
    "AWAITING_HUMAN_INTERVENTION",
    "AWAITING_CREDENTIALS",
    "PREPARING",
  ].includes(status);
}

function canSubmit(status: string) {
  return ["READY_FOR_REVIEW", "SUBMISSION_FAILED"].includes(status);
}

function companyInitials(name: string) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() || "")
    .join("");
}

function providerLabel(provider: string) {
  const p = provider.toLowerCase();
  if (p === "adzuna") return "Adzuna";
  return provider.charAt(0).toUpperCase() + provider.slice(1);
}

export default function ApplicationsPage() {
  const [items, setItems] = useState<AppItem[]>([]);
  const [selected, setSelected] = useState<AppItem | null>(null);
  const [events, setEvents] = useState<AppEvent[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [eventsLoading, setEventsLoading] = useState(false);
  const [busy, setBusy] = useState("");
  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");

  async function load(silent = false) {
    if (!silent) {
      setLoading(true);
      setError("");
    }
    try {
      const data = (await applicationsApi.list({ page_size: 100 })) as {
        items: AppItem[];
        total: number;
      };
      const sorted = [...data.items].sort(
        (a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()
      );
      setItems(sorted);
      setSelected((prev) => {
        if (!sorted.length) return null;
        if (prev && sorted.some((a) => a.id === prev.id)) {
          return sorted.find((a) => a.id === prev.id) || sorted[0];
        }
        return sorted[0];
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load applications");
    } finally {
      setLoading(false);
    }
  }

  async function loadEvents(appId: string) {
    setEventsLoading(true);
    try {
      const data = (await applicationsApi.events(appId)) as AppEvent[];
      setEvents(data);
    } catch {
      setEvents([]);
    } finally {
      setEventsLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  useLiveRefresh(
    async () => {
      await load(true);
      if (selected?.id) {
        try {
          const data = (await applicationsApi.events(selected.id)) as AppEvent[];
          setEvents(data);
        } catch {
          /* ignore */
        }
      }
    },
    { intervalMs: 5000 }
  );

  useEffect(() => {
    if (selected?.id) loadEvents(selected.id);
    else setEvents([]);
  }, [selected?.id]);

  const filtered = useMemo(() => {
    const query = q.trim().toLowerCase();
    return items.filter((a) => {
      if (statusFilter !== "all" && a.status !== statusFilter) return false;
      if (!query) return true;
      const hay =
        `${a.job_title} ${a.employer_name} ${a.status} ${a.submission_confirmation || ""}`.toLowerCase();
      return hay.includes(query);
    });
  }, [items, q, statusFilter]);

  useEffect(() => {
    if (!filtered.length) {
      setSelected(null);
      return;
    }
    if (!selected || !filtered.some((a) => a.id === selected.id)) {
      setSelected(filtered[0]);
    }
  }, [filtered, selected]);

  const stats = useMemo(() => {
    const submitted = items.filter((a) => a.status === "SUBMITTED").length;
    const needsYou = items.filter((a) =>
      [
        "READY_FOR_REVIEW",
        "AWAITING_HUMAN_INTERVENTION",
        "AWAITING_CREDENTIALS",
        "CONFIRMATION_PENDING",
      ].includes(a.status)
    ).length;
    const failed = items.filter((a) => a.status === "SUBMISSION_FAILED").length;
    return { total: items.length, submitted, needsYou, failed };
  }, [items]);

  async function approve(id: string) {
    setBusy(`approve:${id}`);
    setError("");
    try {
      await applicationsApi.approve(id, { notes: "Approved from applications" });
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Approve failed");
    } finally {
      setBusy("");
    }
  }

  async function submit(id: string) {
    setBusy(`submit:${id}`);
    setError("");
    try {
      await applicationsApi.submit(id);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Submit failed");
    } finally {
      setBusy("");
    }
  }

  return (
    <AppShell>
      <div className="mb-1.5 flex items-center gap-1.5 text-[12px] text-ink-muted">
        <Link href="/overview" className="hover:text-ink-secondary">
          Home
        </Link>
        <span className="text-ink-muted/70">/</span>
        <span className="text-ink-secondary">Applications</span>
      </div>

      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#e8f3ff] text-[#175cd3]">
              <FileText className="h-4 w-4" />
            </div>
            <h1 className="text-[26px] font-semibold leading-tight tracking-[-0.02em] text-slate-900">
              Applications
            </h1>
          </div>
          <p className="mt-2 max-w-2xl text-[14px] leading-relaxed text-ink-secondary">
            Track prepared and submitted applications. Status becomes Submitted only after
            employer confirmation.
          </p>
        </div>
        <div className="flex items-center gap-2 self-start sm:self-auto">
          <Link
            href="/review"
            className="inline-flex h-10 items-center gap-2 rounded-xl bg-white px-3.5 text-sm font-semibold text-slate-900 shadow-tile ring-1 ring-black/[0.04] transition hover:bg-[#f8f9fb]"
          >
            <Inbox className="h-3.5 w-3.5 text-ink-muted" />
            Review queue
          </Link>
          <button
            type="button"
            onClick={() => load()}
            disabled={loading}
            className="inline-flex h-10 items-center gap-2 rounded-xl bg-white px-3.5 text-sm font-semibold text-slate-900 shadow-tile ring-1 ring-black/[0.04] transition hover:bg-[#f8f9fb] disabled:opacity-60"
          >
            <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} />
            Refresh
          </button>
        </div>
      </div>

      <ErrorBanner message={error} />

      <div className="mb-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[
          {
            label: "Total applications",
            value: stats.total,
            icon: ClipboardList,
            iconBg: "bg-[#e8f3ff] text-[#175cd3]",
          },
          {
            label: "Submitted",
            value: stats.submitted,
            icon: Send,
            iconBg: "bg-[#eff4ff] text-[#2557e6]",
          },
          {
            label: "Needs attention",
            value: stats.needsYou,
            icon: CircleAlert,
            iconBg: "bg-[#fff4e5] text-[#b45309]",
          },
          {
            label: "Failed",
            value: stats.failed,
            icon: XCircle,
            iconBg: "bg-[#fdecec] text-[#b42318]",
          },
        ].map((s) => {
          const Icon = s.icon;
          return (
            <div
              key={s.label}
              className="rounded-2xl bg-white p-4 border border-line shadow-tile"
            >
              <div className="flex items-start justify-between gap-3">
                <div
                  className={cn(
                    "flex h-10 w-10 items-center justify-center rounded-xl",
                    s.iconBg
                  )}
                >
                  <Icon className="h-4 w-4" />
                </div>
              </div>
              <p className="mt-3 text-[12px] font-medium text-ink-muted">{s.label}</p>
              <p className="mt-1 text-[1.75rem] font-semibold tabular-nums tracking-tight text-slate-900">
                {s.value}
              </p>
            </div>
          );
        })}
      </div>

      <div className="mb-5 flex flex-col gap-3 rounded-2xl bg-white p-3 border border-line shadow-tile lg:flex-row lg:items-center">
        <div className="relative min-w-0 flex-1">
          <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-muted" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search title, employer, status…"
            className="h-11 w-full rounded-xl bg-[#f4f6f8] pl-10 pr-10 text-sm text-slate-900 ring-1 ring-inset ring-transparent placeholder:text-ink-muted focus:outline-none focus:ring-2 focus:ring-[#2557e6]/25"
          />
          {q && (
            <button
              type="button"
              onClick={() => setQ("")}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-ink-muted hover:text-slate-900"
              aria-label="Clear search"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-1">
          {STATUS_FILTERS.map((f) => {
            const Icon = f.icon;
            return (
              <button
                key={f.id}
                type="button"
                onClick={() => setStatusFilter(f.id)}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-lg px-2.5 py-2 text-[12px] font-semibold transition",
                  statusFilter === f.id
                    ? "bg-[#2557e6] text-white"
                    : "text-ink-secondary hover:bg-[#f4f6f8] hover:text-slate-900"
                )}
              >
                <Icon className="h-3.5 w-3.5" />
                {f.label}
              </button>
            );
          })}
        </div>
      </div>

      {loading && !items.length ? (
        <div className="flex h-72 flex-col items-center justify-center gap-3 rounded-2xl bg-white text-sm text-ink-secondary border border-line shadow-tile">
          <Loader2 className="h-5 w-5 animate-spin text-ink-muted" />
          Loading applications…
        </div>
      ) : !items.length ? (
        <div className="rounded-2xl bg-white px-6 py-16 text-center border border-line shadow-tile">
          <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-[#e8f3ff] text-[#175cd3]">
            <FileText className="h-5 w-5" />
          </div>
          <h2 className="text-base font-semibold text-slate-900">No applications yet</h2>
          <p className="mx-auto mt-2 max-w-md text-sm text-ink-secondary">
            Prepare applications from Matched Jobs, or let Autopilot prepare strong APPLY matches
            automatically.
          </p>
          <div className="mt-6 flex flex-wrap items-center justify-center gap-2">
            <Link
              href="/matches"
              className="inline-flex h-10 items-center gap-2 rounded-xl bg-[#2557e6] px-4 text-sm font-semibold text-white hover:bg-[#1d46cc]"
            >
              <FileCheck2 className="h-3.5 w-3.5" />
              Matched Jobs
            </Link>
            <Link
              href="/autopilot"
              className="inline-flex h-10 items-center gap-2 rounded-xl bg-white px-4 text-sm font-semibold text-slate-900 ring-1 ring-inset ring-[#d9dde3] hover:bg-[#f8f9fb]"
            >
              Open Autopilot
            </Link>
          </div>
        </div>
      ) : !filtered.length ? (
        <div className="rounded-2xl bg-white px-6 py-14 text-center text-sm text-ink-secondary border border-line shadow-tile">
          No applications for the current filters.
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[minmax(300px,0.92fr)_minmax(0,1.28fr)]">
          <div className="overflow-hidden rounded-2xl bg-white border border-line shadow-tile">
            <div className="flex items-center justify-between border-b border-[#eef0f3] px-4 py-3">
              <p className="text-[13px] font-semibold text-slate-900">
                {filtered.length} application{filtered.length === 1 ? "" : "s"}
              </p>
              <p className="text-[11px] text-ink-muted">Newest first</p>
            </div>
            <ul className="max-h-[72vh] divide-y divide-[#eef0f3] overflow-y-auto">
              {filtered.map((app) => {
                const active = selected?.id === app.id;
                return (
                  <li key={app.id}>
                    <button
                      type="button"
                      onClick={() => setSelected(app)}
                      className={cn(
                        "relative w-full px-4 py-3.5 text-left transition",
                        active ? "bg-[#eef6ff]" : "hover:bg-[#f8f9fb]"
                      )}
                    >
                      {active && (
                        <span className="absolute inset-y-0 left-0 w-1 rounded-r-full bg-[#175cd3]" />
                      )}
                      <div className="flex items-start gap-3">
                        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#f4f6f8] text-[11px] font-bold text-slate-900">
                          {companyInitials(app.employer_name)}
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="flex items-start justify-between gap-2">
                            <div className="min-w-0">
                              <p className="truncate text-[13px] font-semibold text-slate-900">
                                {app.job_title}
                              </p>
                              <p className="mt-0.5 truncate text-[12px] text-ink-secondary">
                                {app.employer_name}
                              </p>
                            </div>
                            <span
                              className={cn(
                                "inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold",
                                statusTone(app.status)
                              )}
                            >
                              <StatusIcon status={app.status} className="h-3 w-3" />
                              {formatStatusLabel(app.status)}
                            </span>
                          </div>
                          <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-ink-muted">
                            <span className="inline-flex items-center gap-1 capitalize">
                              <Building2 className="h-3 w-3" />
                              {providerLabel(app.provider)}
                            </span>
                            <span className="inline-flex items-center gap-1">
                              <Clock3 className="h-3 w-3" />
                              {formatDate(app.updated_at)}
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

          <div className="rounded-2xl bg-white p-6 border border-line shadow-tile lg:sticky lg:top-6 lg:h-fit">
            {selected ? (
              <div className="space-y-5">
                <div>
                  <div className="mb-3 flex flex-wrap items-center gap-2">
                    <span
                      className={cn(
                        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold",
                        statusTone(selected.status)
                      )}
                    >
                      <StatusIcon status={selected.status} />
                      {formatStatusLabel(selected.status)}
                    </span>
                    <span
                      className={cn(
                        "rounded-full px-2.5 py-0.5 text-[11px] font-semibold",
                        "bg-[#eff4ff] text-[#2557e6]"
                      )}
                    >
                      {providerLabel(selected.provider)}
                    </span>
                  </div>
                  <div className="flex items-start gap-3.5">
                    <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-[#f4f6f8] text-sm font-bold text-slate-900">
                      {companyInitials(selected.employer_name)}
                    </div>
                    <div className="min-w-0">
                      <h2 className="text-[1.35rem] font-semibold leading-snug tracking-tight text-slate-900">
                        {selected.job_title}
                      </h2>
                      <p className="mt-1.5 inline-flex items-center gap-1.5 text-sm text-ink-secondary">
                        <Building2 className="h-3.5 w-3.5 text-ink-muted" />
                        {selected.employer_name}
                      </p>
                    </div>
                  </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  {[
                    {
                      label: "Created",
                      value: formatDate(selected.created_at),
                      icon: Clock3,
                    },
                    {
                      label: "Submitted",
                      value: formatDate(selected.submitted_at),
                      icon: Send,
                    },
                    {
                      label: "Confirmation",
                      value: selected.submission_confirmation || "—",
                      icon: MailCheck,
                    },
                    {
                      label: "External ref",
                      value: selected.external_application_ref || "—",
                      icon: Hash,
                    },
                  ].map((row) => {
                    const Icon = row.icon;
                    return (
                      <div
                        key={row.label}
                        className="rounded-xl bg-[#f8f9fb] px-3.5 py-3"
                      >
                        <p className="inline-flex items-center gap-1.5 text-[11px] font-medium text-ink-muted">
                          <Icon className="h-3 w-3" />
                          {row.label}
                        </p>
                        <p className="mt-1 break-all text-sm font-semibold text-slate-900">
                          {row.value}
                        </p>
                      </div>
                    );
                  })}
                </div>

                <div>
                  <p className="mb-2.5 text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                    Documents
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {selected.tailored_cv_document_id ? (
                      <a
                        href={applicationsApi.documentUrl(selected.id, "cv")}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1.5 rounded-lg bg-[#eff4ff] px-2.5 py-1.5 text-[12px] font-medium text-[#2557e6] transition hover:bg-[#dbe6fe]"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        Download CV
                      </a>
                    ) : (
                      <span className="inline-flex items-center gap-1.5 rounded-lg bg-[#f4f6f8] px-2.5 py-1.5 text-[12px] font-medium text-ink-muted">
                        <FileText className="h-3.5 w-3.5" />
                        CV pending
                      </span>
                    )}
                    {selected.cover_letter_document_id ? (
                      <a
                        href={applicationsApi.documentUrl(selected.id, "cover_letter")}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1.5 rounded-lg bg-[#eff4ff] px-2.5 py-1.5 text-[12px] font-medium text-[#2557e6] transition hover:bg-[#dbe6fe]"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        Download cover letter
                      </a>
                    ) : (
                      <span className="inline-flex items-center gap-1.5 rounded-lg bg-[#f4f6f8] px-2.5 py-1.5 text-[12px] font-medium text-ink-muted">
                        <FileText className="h-3.5 w-3.5" />
                        Cover letter pending
                      </span>
                    )}
                    {selected.requires_external_completion && (
                      <span className="inline-flex items-center gap-1.5 rounded-lg bg-[#fff4e5] px-2.5 py-1.5 text-[12px] font-medium text-[#b45309]">
                        <AlertTriangle className="h-3.5 w-3.5" />
                        External completion required
                      </span>
                    )}
                  </div>
                </div>

                {selected.intervention_reason && (
                  <div className="flex gap-3 rounded-xl border border-[#f5d9a8] bg-[#fff8eb] px-4 py-3">
                    <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-[#b45309]" />
                    <p className="text-sm text-[#92400e]">{selected.intervention_reason}</p>
                  </div>
                )}
                {selected.error_message && (
                  <div className="flex gap-3 rounded-xl border border-red-200/80 bg-red-50/70 px-4 py-3">
                    <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#b42318]" />
                    <p className="text-sm text-red-800">{selected.error_message}</p>
                  </div>
                )}

                {!!selected.sensitive_questions_pending?.length && (
                  <div>
                    <p className="mb-2.5 inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                      <KeyRound className="h-3 w-3" />
                      Sensitive questions pending
                    </p>
                    <ul className="space-y-1.5">
                      {selected.sensitive_questions_pending.map((question) => (
                        <li
                          key={question}
                          className="rounded-lg bg-[#fff4e5] px-3 py-2 text-[13px] text-[#92400e]"
                        >
                          {question}
                        </li>
                      ))}
                    </ul>
                    <Link
                      href="/review"
                      className="mt-2.5 inline-flex items-center gap-1 text-[12px] font-semibold text-[#2557e6] hover:underline"
                    >
                      <Inbox className="h-3.5 w-3.5" />
                      Answer in review queue
                    </Link>
                  </div>
                )}

                <div className="flex flex-wrap gap-2.5">
                  {canApprove(selected.status) && (
                    <button
                      type="button"
                      onClick={() => approve(selected.id)}
                      disabled={!!busy}
                      className="inline-flex h-10 items-center gap-2 rounded-xl bg-white px-4 text-sm font-semibold text-slate-900 ring-1 ring-inset ring-[#d9dde3] transition hover:bg-[#f8f9fb] disabled:opacity-60"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      {busy === `approve:${selected.id}` ? "Approving…" : "Approve"}
                    </button>
                  )}
                  {canSubmit(selected.status) && (
                    <button
                      type="button"
                      onClick={() => submit(selected.id)}
                      disabled={!!busy || !!selected.sensitive_questions_pending?.length}
                      className="inline-flex h-10 items-center gap-2 rounded-xl bg-[#2557e6] px-4 text-sm font-semibold text-white transition hover:bg-[#1d46cc] disabled:opacity-60"
                    >
                      <Send className="h-3.5 w-3.5" />
                      {busy === `submit:${selected.id}` ? "Submitting…" : "Submit"}
                    </button>
                  )}
                  {selected.application_url && (
                    <a
                      href={selected.application_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex h-10 items-center gap-2 rounded-xl bg-white px-4 text-sm font-semibold text-slate-900 ring-1 ring-inset ring-[#d9dde3] transition hover:bg-[#f8f9fb]"
                    >
                      Employer link
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                  )}
                </div>

                <div>
                  <p className="mb-3 inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                    <Clock3 className="h-3 w-3" />
                    Activity timeline
                  </p>
                  {eventsLoading ? (
                    <div className="flex items-center gap-2 text-sm text-ink-secondary">
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Loading events…
                    </div>
                  ) : !events.length ? (
                    <div className="rounded-xl bg-[#f8f9fb] px-4 py-6 text-center text-sm text-ink-secondary">
                      No events recorded yet.
                    </div>
                  ) : (
                    <ol>
                      {events.map((ev, idx) => {
                        const last = idx === events.length - 1;
                        const Icon = eventIcon(ev.event_type);
                        return (
                          <li key={ev.id} className="relative flex gap-3 pb-5 last:pb-0">
                            {!last && (
                              <span className="absolute left-[11px] top-6 h-[calc(100%-14px)] w-px bg-[#e8eaee]" />
                            )}
                            <span className="relative z-[1] flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#2557e6] text-white">
                              <Icon className="h-3 w-3" />
                            </span>
                            <div className="min-w-0 pt-0.5">
                              <div className="flex flex-wrap items-baseline gap-x-2">
                                <p className="text-sm font-medium capitalize text-slate-900">
                                  {ev.event_type.replace(/_/g, " ")}
                                </p>
                                <span className="text-[12px] text-ink-muted">
                                  {formatDate(ev.timestamp)}
                                </span>
                              </div>
                              {ev.description && (
                                <p className="mt-0.5 text-[13px] text-ink-secondary">
                                  {ev.description}
                                </p>
                              )}
                            </div>
                          </li>
                        );
                      })}
                    </ol>
                  )}
                </div>
              </div>
            ) : (
              <p className="py-16 text-center text-sm text-ink-secondary">
                Select an application to view details.
              </p>
            )}
          </div>
        </div>
      )}
    </AppShell>
  );
}
