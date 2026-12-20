"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowUpRight,
  Check,
  FileText,
  KeyRound,
  Loader2,
  RefreshCw,
  Search,
  ShieldAlert,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ErrorBanner } from "@/components/ui";
import { applicationsApi } from "@/lib/api";
import { useLiveRefresh } from "@/lib/useLiveRefresh";
import { cn, formatDate } from "@/lib/utils";

type AppItem = {
  id: string;
  employer_name: string;
  job_title: string;
  status: string;
  provider?: string;
  sensitive_questions_pending: string[];
  intervention_reason: string;
  requires_external_completion: boolean;
  application_url: string;
  error_message?: string;
  tailored_cv_document_id?: string;
  cover_letter_document_id?: string;
  created_at?: string;
  updated_at?: string;
};

type QueueFilter =
  | "all"
  | "READY_FOR_REVIEW"
  | "AWAITING_HUMAN_INTERVENTION"
  | "AWAITING_CREDENTIALS";

const FILTERS: { id: QueueFilter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "READY_FOR_REVIEW", label: "Ready" },
  { id: "AWAITING_HUMAN_INTERVENTION", label: "Answers" },
  { id: "AWAITING_CREDENTIALS", label: "Credentials" },
];

function statusMeta(status: string) {
  const s = status.toUpperCase();
  if (s === "READY_FOR_REVIEW") {
    return {
      label: "Ready to approve",
      tone: "text-[#8a5a12]",
      soft: "bg-[#fbf6eb] text-[#8a5a12]",
      dot: "bg-[#c9952a]",
      bar: "bg-[#c9952a]",
    };
  }
  if (s === "AWAITING_HUMAN_INTERVENTION") {
    return {
      label: "Needs answers",
      tone: "text-[#9b2c2c]",
      soft: "bg-[#fdf2f2] text-[#9b2c2c]",
      dot: "bg-[#c53030]",
      bar: "bg-[#c53030]",
    };
  }
  if (s === "AWAITING_CREDENTIALS") {
    return {
      label: "Credentials",
      tone: "text-[#3d5a80]",
      soft: "bg-[#f0f4f9] text-[#3d5a80]",
      dot: "bg-[#4a6fa5]",
      bar: "bg-[#4a6fa5]",
    };
  }
  return {
    label: status.replace(/_/g, " ").toLowerCase(),
    tone: "text-ink-muted",
    soft: "bg-[#f4f6f8] text-ink-secondary",
    dot: "bg-ink-muted",
    bar: "bg-ink-muted",
  };
}

function reasonCopy(app: AppItem) {
  if (app.status === "AWAITING_CREDENTIALS") {
    return "Complete this application on the employer's site using the original link.";
  }
  if (app.sensitive_questions_pending?.length) {
    return "Sensitive questions must be answered by you — CareerOS will not invent them.";
  }
  if (app.requires_external_completion) {
    return "Finish the remaining steps on the employer site.";
  }
  if (app.status === "READY_FOR_REVIEW") {
    return "Package is ready. Review documents, then approve.";
  }
  return app.intervention_reason || "This application is waiting on you.";
}

function companyInitials(name: string) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() || "")
    .join("");
}

function providerLabel(provider?: string) {
  if (!provider) return null;
  const p = provider.toLowerCase();
  if (p === "adzuna") return "Adzuna";
  return provider.charAt(0).toUpperCase() + provider.slice(1);
}

export default function ReviewPage() {
  const [items, setItems] = useState<AppItem[]>([]);
  const [selected, setSelected] = useState<AppItem | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<QueueFilter>("all");
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [notes, setNotes] = useState("");
  const [submittedRef, setSubmittedRef] = useState("");
  const [submittedNote, setSubmittedNote] = useState("");

  async function load(silent = false) {
    if (!silent) {
      setLoading(true);
      setError("");
    }
    try {
      const data = (await applicationsApi.list({
        review_queue: true,
        page_size: 100,
      })) as { items: AppItem[] };
      const sorted = [...data.items].sort(
        (a, b) =>
          new Date(b.updated_at || b.created_at || 0).getTime() -
          new Date(a.updated_at || a.created_at || 0).getTime()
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
      setError(e instanceof Error ? e.message : "Failed to load review queue");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  useLiveRefresh(() => load(true), { intervalMs: 5000 });

  useEffect(() => {
    if (!selected) {
      setAnswers({});
      setNotes("");
      setSubmittedRef("");
      setSubmittedNote("");
      return;
    }
    const next: Record<string, string> = {};
    for (const question of selected.sensitive_questions_pending || []) {
      next[question] = "";
    }
    setAnswers(next);
    setNotes("");
    setSubmittedRef("");
    setSubmittedNote("");
  }, [selected?.id]);

  // Adzuna links block automated browsers, so these are submitted by hand on the employer site.
  const isAssisted = (app: AppItem | null) =>
    !!app &&
    app.provider?.toLowerCase() === "adzuna" &&
    app.status === "AWAITING_HUMAN_INTERVENTION" &&
    !app.sensitive_questions_pending?.length;

  const filtered = useMemo(() => {
    const query = q.trim().toLowerCase();
    return items.filter((a) => {
      if (filter !== "all" && a.status !== filter) return false;
      if (!query) return true;
      return `${a.job_title} ${a.employer_name} ${a.intervention_reason || ""}`
        .toLowerCase()
        .includes(query);
    });
  }, [items, q, filter]);

  useEffect(() => {
    if (!filtered.length) {
      setSelected(null);
      return;
    }
    if (!selected || !filtered.some((a) => a.id === selected.id)) {
      setSelected(filtered[0]);
    }
  }, [filtered, selected]);

  const stats = useMemo(
    () => ({
      total: items.length,
      ready: items.filter((a) => a.status === "READY_FOR_REVIEW").length,
      answers: items.filter((a) => a.status === "AWAITING_HUMAN_INTERVENTION").length,
      credentials: items.filter((a) => a.status === "AWAITING_CREDENTIALS").length,
    }),
    [items]
  );

  const unanswered = useMemo(() => {
    if (!selected?.sensitive_questions_pending?.length) return [];
    return selected.sensitive_questions_pending.filter(
      (question) => !(answers[question] || "").trim()
    );
  }, [selected, answers]);

  const checklist = useMemo(() => {
    if (!selected) return [];
    return [
      {
        label: "Tailored CV",
        done: !!selected.tailored_cv_document_id,
        href: selected.tailored_cv_document_id
          ? applicationsApi.documentUrl(selected.id, "cv")
          : undefined,
      },
      {
        label: "Cover letter",
        done: !!selected.cover_letter_document_id,
        href: selected.cover_letter_document_id
          ? applicationsApi.documentUrl(selected.id, "cover_letter")
          : undefined,
      },
      {
        label: "Sensitive answers",
        done:
          !selected.sensitive_questions_pending?.length || unanswered.length === 0,
        hidden: !selected.sensitive_questions_pending?.length,
        href: undefined as string | undefined,
      },
      {
        label: "Board credentials",
        done: selected.status !== "AWAITING_CREDENTIALS",
        hidden: selected.status !== "AWAITING_CREDENTIALS",
        href: undefined as string | undefined,
      },
    ].filter((item) => !item.hidden);
  }, [selected, unanswered]);

  async function approveSelected() {
    if (!selected) return;
    if (unanswered.length) {
      setError("Answer every sensitive question before approving.");
      return;
    }
    setBusy(`approve:${selected.id}`);
    setError("");
    try {
      const payloadAnswers: Record<string, string> = {};
      for (const [key, value] of Object.entries(answers)) {
        if (value.trim()) payloadAnswers[key] = value.trim();
      }
      await applicationsApi.approve(selected.id, {
        answers: payloadAnswers,
        notes: notes.trim() || "Approved from review queue",
      });
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Approve failed");
    } finally {
      setBusy("");
    }
  }

  async function submitSelected() {
    if (!selected) return;
    if (selected.sensitive_questions_pending?.length) {
      setError("Resolve sensitive questions before submitting.");
      return;
    }
    setBusy(`submit:${selected.id}`);
    setError("");
    try {
      await applicationsApi.submit(selected.id);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Submit failed");
    } finally {
      setBusy("");
    }
  }

  async function markSubmittedSelected() {
    if (!selected) return;
    setBusy(`mark:${selected.id}`);
    setError("");
    try {
      await applicationsApi.markSubmitted(selected.id, {
        reference: submittedRef.trim(),
        note: submittedNote.trim(),
      });
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not mark as submitted");
    } finally {
      setBusy("");
    }
  }

  const assisted = isAssisted(selected);
  const meta = selected ? statusMeta(selected.status) : null;
  const doneCount = checklist.filter((c) => c.done).length;

  return (
    <AppShell>
      <div className="relative">

        <div className="relative space-y-6">
          {/* Header */}
          <div className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
            <div className="max-w-2xl">
              <h1 className="text-[26px] font-semibold leading-tight tracking-[-0.02em] text-slate-900">
                Review Queue
              </h1>
              <p className="mt-1 max-w-xl text-[14px] leading-relaxed text-slate-500">
                Approve prepared packages, answer sensitive questions, and unblock
                credentials — nothing ships without you.
              </p>
            </div>

            <div className="flex items-center gap-2 self-start lg:self-auto">
              <Link
                href="/applications"
                className="inline-flex h-10 items-center gap-2 rounded-xl border border-line bg-white px-3.5 text-[13px] font-semibold text-slate-900 shadow-tile transition hover:bg-[#f8f9fb]"
              >
                <FileText className="h-3.5 w-3.5 text-ink-muted" />
                Applications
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

          {/* Metrics */}
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {[
              {
                label: "In queue",
                value: stats.total,
                hint: "Awaiting your action",
              },
              {
                label: "Ready",
                value: stats.ready,
                hint: "Can approve now",
              },
              {
                label: "Answers",
                value: stats.answers,
                hint: "Sensitive fields open",
              },
              {
                label: "Credentials",
                value: stats.credentials,
                hint: "Board login required",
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

          {/* Toolbar */}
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
                placeholder="Filter by title or company"
                className="h-10 w-full rounded-xl border border-line bg-[#fafbfc] pl-9 pr-3 text-[13px] text-slate-900 placeholder:text-ink-muted focus:border-[#2557e6]/40 focus:bg-white focus:outline-none"
              />
            </div>
          </div>

          {loading && !items.length ? (
            <div className="flex h-80 flex-col items-center justify-center gap-3 rounded-2xl border border-line bg-white text-[14px] text-ink-muted shadow-tile">
              <Loader2 className="h-5 w-5 animate-spin" />
              Loading queue…
            </div>
          ) : !items.length ? (
            <div className="rounded-2xl border border-line bg-white px-6 py-20 text-center shadow-tile">
              <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-700">
                <Check className="h-6 w-6" strokeWidth={2.5} />
              </div>
              <p className="mt-5 text-2xl font-semibold text-slate-900">
                Nothing waiting
              </p>
              <p className="mx-auto mt-3 max-w-md text-[14px] leading-relaxed text-ink-secondary">
                When Autopilot prepares an application that needs your judgment, it will
                land here.
              </p>
              <Link
                href="/matches"
                className="mt-8 inline-flex h-11 items-center rounded-xl bg-[#2557e6] px-5 text-[13px] font-semibold text-white transition hover:bg-[#1d46cc]"
              >
                Browse matched jobs
              </Link>
            </div>
          ) : !filtered.length ? (
            <div className="rounded-2xl border border-line bg-white px-6 py-16 text-center text-[14px] text-ink-muted shadow-tile">
              No items match this filter.
            </div>
          ) : (
            <div className="grid gap-4 lg:grid-cols-[minmax(320px,0.92fr)_minmax(0,1.28fr)]">
              {/* List panel */}
              <div className="overflow-hidden rounded-2xl border border-line bg-white shadow-tile">
                <div className="flex items-center justify-between border-b border-[#eef0f3] px-4 py-3.5">
                  <div>
                    <p className="text-[13px] font-semibold text-slate-900">
                      {filtered.length} waiting
                    </p>
                    <p className="mt-0.5 text-[11px] text-ink-muted">
                      Select an item to review
                    </p>
                  </div>
                </div>
                <ul className="max-h-[68vh] divide-y divide-[#eef0f3] overflow-y-auto">
                  {filtered.map((app) => {
                    const active = selected?.id === app.id;
                    const s = statusMeta(app.status);
                    return (
                      <li key={app.id}>
                        <button
                          type="button"
                          onClick={() => setSelected(app)}
                          className={cn(
                            "relative w-full px-4 py-4 text-left transition",
                            active ? "bg-[#f5f8ff]" : "hover:bg-[#fafbfc]"
                          )}
                        >
                          {active && (
                            <span
                              className={cn(
                                "absolute inset-y-3 left-0 w-[3px] rounded-r-full",
                                s.bar
                              )}
                            />
                          )}
                          <div className="flex items-start gap-3">
                            <div
                              className={cn(
                                "flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-[11px] font-bold tracking-tight",
                                active
                                  ? "bg-[#2557e6] text-white"
                                  : "bg-[#f0f2f5] text-slate-900"
                              )}
                            >
                              {companyInitials(app.employer_name)}
                            </div>
                            <div className="min-w-0 flex-1">
                              <p className="truncate text-[13px] font-semibold tracking-tight text-slate-900">
                                {app.job_title}
                              </p>
                              <p className="mt-0.5 truncate text-[12px] text-ink-secondary">
                                {app.employer_name}
                                {providerLabel(app.provider)
                                  ? ` · ${providerLabel(app.provider)}`
                                  : ""}
                              </p>
                              <div className="mt-2.5 flex flex-wrap items-center gap-2">
                                <span
                                  className={cn(
                                    "inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 text-[11px] font-medium",
                                    s.soft
                                  )}
                                >
                                  <span className={cn("h-1.5 w-1.5 rounded-full", s.dot)} />
                                  {s.label}
                                </span>
                                {app.updated_at && (
                                  <span className="text-[11px] text-ink-muted">
                                    {formatDate(app.updated_at)}
                                  </span>
                                )}
                              </div>
                            </div>
                          </div>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </div>

              {/* Detail panel */}
              <div className="rounded-2xl border border-line bg-white shadow-[0_8px_30px_rgba(16,23,33,0.04)] lg:sticky lg:top-6 lg:h-fit">
                {selected && meta ? (
                  <div>
                    <div className="border-b border-[#eef0f3] px-6 py-5">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={cn(
                            "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[11px] font-semibold",
                            meta.soft
                          )}
                        >
                          <span className={cn("h-1.5 w-1.5 rounded-full", meta.dot)} />
                          {meta.label}
                        </span>
                        {selected.provider && (
                          <span className="rounded-md bg-[#f4f6f8] px-2.5 py-1 text-[11px] font-medium text-ink-secondary">
                            {providerLabel(selected.provider)}
                          </span>
                        )}
                      </div>

                      <div className="mt-4 flex items-start gap-4">
                        <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-[#0c1222] text-sm font-bold text-white">
                          {companyInitials(selected.employer_name)}
                        </div>
                        <div className="min-w-0">
                          <h2 className="text-[1.55rem] font-semibold leading-snug tracking-tight text-slate-900">
                            {selected.job_title}
                          </h2>
                          <p className="mt-1.5 text-[14px] text-ink-secondary">
                            {selected.employer_name}
                          </p>
                        </div>
                      </div>

                      <p className="mt-4 rounded-xl bg-[#f7f8fa] px-4 py-3 text-[13px] leading-relaxed text-ink-secondary">
                        {reasonCopy(selected)}
                      </p>
                    </div>

                    <div className="space-y-6 px-6 py-5">
                      {selected.error_message && (
                        <div className="rounded-xl border border-[#f0c9c9] bg-[#fdf6f6] px-4 py-3 text-[13px] leading-relaxed text-[#9b2c2c]">
                          {selected.error_message}
                        </div>
                      )}

                      {assisted && (
                        <div className="space-y-4 rounded-2xl border border-[#dbe6fe] bg-[#f5f8ff] p-5">
                          <div>
                            <p className="text-[14px] font-semibold text-slate-900">
                              Submit with your documents
                            </p>
                            <p className="mt-1 text-[13px] leading-relaxed text-ink-secondary">
                              Open the job, upload the tailored CV and cover letter on the
                              employer&apos;s form, submit it there, then record it here.
                            </p>
                          </div>
                          <div className="flex flex-wrap gap-2">
                            {selected.application_url && (
                              <a
                                href={selected.application_url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex h-10 items-center gap-1.5 rounded-xl bg-[#2557e6] px-4 text-[13px] font-semibold text-white transition hover:bg-[#1d46cc]"
                              >
                                Open job
                                <ArrowUpRight className="h-3.5 w-3.5" />
                              </a>
                            )}
                            {selected.tailored_cv_document_id && (
                              <a
                                href={applicationsApi.documentUrl(selected.id, "cv")}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex h-10 items-center gap-1.5 rounded-xl border border-line bg-white px-4 text-[13px] font-semibold text-slate-900 transition hover:bg-white"
                              >
                                <FileText className="h-3.5 w-3.5" />
                                Download CV
                              </a>
                            )}
                            {selected.cover_letter_document_id && (
                              <a
                                href={applicationsApi.documentUrl(selected.id, "cover_letter")}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex h-10 items-center gap-1.5 rounded-xl border border-line bg-white px-4 text-[13px] font-semibold text-slate-900 transition hover:bg-white"
                              >
                                <FileText className="h-3.5 w-3.5" />
                                Download cover letter
                              </a>
                            )}
                          </div>
                          <div className="grid gap-3 sm:grid-cols-2">
                            <input
                              value={submittedRef}
                              onChange={(e) => setSubmittedRef(e.target.value)}
                              placeholder="Reference (optional), e.g. employer reply no."
                              className="h-11 w-full rounded-xl border border-line bg-white px-3.5 text-[14px] text-slate-900 placeholder:text-ink-muted focus:border-[#2557e6]/40 focus:outline-none"
                            />
                            <input
                              value={submittedNote}
                              onChange={(e) => setSubmittedNote(e.target.value)}
                              placeholder="Note (optional)"
                              className="h-11 w-full rounded-xl border border-line bg-white px-3.5 text-[14px] text-slate-900 placeholder:text-ink-muted focus:border-[#2557e6]/40 focus:outline-none"
                            />
                          </div>
                          <button
                            type="button"
                            onClick={markSubmittedSelected}
                            disabled={!!busy}
                            className="inline-flex h-11 items-center rounded-xl bg-emerald-600 px-5 text-[13px] font-semibold text-white transition hover:bg-emerald-700 disabled:opacity-50"
                          >
                            {busy === `mark:${selected.id}` ? "Saving…" : "I submitted this application"}
                          </button>
                        </div>
                      )}

                      {/* Readiness */}
                      <div>
                        <div className="mb-3 flex items-center justify-between">
                          <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-ink-muted">
                            Readiness
                          </p>
                          <p className="text-[12px] font-medium text-ink-secondary">
                            {doneCount}/{checklist.length} complete
                          </p>
                        </div>
                        <div className="mb-3 h-1.5 overflow-hidden rounded-full bg-[#eef0f3]">
                          <div
                            className="h-full rounded-full bg-[#2557e6] transition-all"
                            style={{
                              width: `${checklist.length ? (doneCount / checklist.length) * 100 : 0}%`,
                            }}
                          />
                        </div>
                        <ul className="grid gap-2 sm:grid-cols-2">
                          {checklist.map((item) => (
                            <li
                              key={item.label}
                              className={cn(
                                "flex items-center gap-2.5 rounded-xl border px-3 py-2.5 text-[13px]",
                                item.done
                                  ? "border-[#dbe6fe] bg-[#f5f8ff] text-slate-900"
                                  : "border-[#e8eaee] bg-[#fafbfc] text-ink-secondary"
                              )}
                            >
                              <span
                                className={cn(
                                  "flex h-5 w-5 shrink-0 items-center justify-center rounded-full",
                                  item.done
                                    ? "bg-emerald-600 text-white"
                                    : "bg-[#e8eaee] text-ink-muted"
                                )}
                              >
                                <Check className="h-3 w-3" strokeWidth={3} />
                              </span>
                              {item.href ? (
                                <a
                                  href={item.href}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="font-medium text-brand-800 underline-offset-2 hover:underline"
                                >
                                  Download {item.label.toLowerCase()}
                                </a>
                              ) : (
                                item.label
                              )}
                            </li>
                          ))}
                        </ul>
                      </div>

                      {selected.status === "AWAITING_CREDENTIALS" && (
                        <div className="rounded-xl border border-[#d7e0ec] bg-[#f5f8fc] px-4 py-4">
                          <div className="flex items-start gap-3">
                            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white text-[#3d5a80] shadow-sm ring-1 ring-[#d7e0ec]">
                              <KeyRound className="h-4 w-4" />
                            </div>
                            <div>
                              <p className="text-[14px] font-semibold text-slate-900">
                                Employer credentials missing
                              </p>
                              <p className="mt-1 text-[13px] leading-relaxed text-ink-secondary">
                                Connect the board account in Integrations, then return here
                                to approve.
                              </p>
                              <Link
                                href="/integrations"
                                className="mt-3 inline-flex items-center gap-1 text-[13px] font-semibold text-[#2557e6] hover:underline"
                              >
                                Open Integrations
                                <ArrowUpRight className="h-3.5 w-3.5" />
                              </Link>
                            </div>
                          </div>
                        </div>
                      )}

                      {!!selected.sensitive_questions_pending?.length && (
                        <div className="space-y-4">
                          <div className="flex items-start gap-3">
                            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#fbf6eb] text-[#8a5a12]">
                              <ShieldAlert className="h-4 w-4" />
                            </div>
                            <div>
                              <p className="text-[14px] font-semibold text-slate-900">
                                Sensitive questions
                              </p>
                              <p className="mt-1 text-[13px] leading-relaxed text-ink-secondary">
                                Right-to-work, visa, criminal history, and demographic
                                fields stay under your control.
                              </p>
                            </div>
                          </div>
                          {selected.sensitive_questions_pending.map((question) => (
                            <div key={question}>
                              <label className="mb-2 block text-[13px] font-medium text-slate-900">
                                {question}
                              </label>
                              <textarea
                                value={answers[question] || ""}
                                onChange={(e) =>
                                  setAnswers((prev) => ({
                                    ...prev,
                                    [question]: e.target.value,
                                  }))
                                }
                                rows={2}
                                placeholder="Your answer"
                                className="w-full resize-y rounded-xl border border-line bg-[#fafbfc] px-3.5 py-3 text-[14px] text-slate-900 placeholder:text-ink-muted focus:border-[#2557e6]/40 focus:bg-white focus:outline-none"
                              />
                            </div>
                          ))}
                        </div>
                      )}

                      <div>
                        <label className="mb-2 block text-[13px] font-medium text-slate-900">
                          Notes{" "}
                          <span className="font-normal text-ink-muted">(optional)</span>
                        </label>
                        <input
                          value={notes}
                          onChange={(e) => setNotes(e.target.value)}
                          placeholder="e.g. Reviewed CV against JD"
                          className="h-11 w-full rounded-xl border border-line bg-[#fafbfc] px-3.5 text-[14px] text-slate-900 placeholder:text-ink-muted focus:border-[#2557e6]/40 focus:bg-white focus:outline-none"
                        />
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-3 border-t border-[#eef0f3] bg-[#fafbfc] px-6 py-4">
                      <button
                        type="button"
                        onClick={approveSelected}
                        disabled={!!busy}
                        className="inline-flex h-11 items-center rounded-xl bg-[#2557e6] px-5 text-[13px] font-semibold text-white transition hover:bg-[#1d46cc] disabled:opacity-50"
                      >
                        {busy === `approve:${selected.id}` ? "Approving…" : "Approve"}
                      </button>
                      {!assisted && (
                        <button
                          type="button"
                          onClick={submitSelected}
                          disabled={
                            !!busy ||
                            !!selected.sensitive_questions_pending?.length ||
                            selected.status === "AWAITING_CREDENTIALS"
                          }
                          className="inline-flex h-11 items-center rounded-xl border border-line bg-white px-4 text-[13px] font-semibold text-slate-900 transition hover:bg-white disabled:opacity-40"
                        >
                          {busy === `submit:${selected.id}` ? "Submitting…" : "Submit now"}
                        </button>
                      )}
                      {selected.application_url && (
                        <a
                          href={selected.application_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex h-11 items-center gap-1.5 rounded-xl px-3 text-[13px] font-semibold text-ink-secondary transition hover:text-slate-900"
                        >
                          {selected.requires_external_completion
                            ? "Complete externally"
                            : "Open posting"}
                          <ArrowUpRight className="h-3.5 w-3.5" />
                        </a>
                      )}
                      <p className="ml-auto text-[12px] text-ink-muted">
                        Updated {formatDate(selected.updated_at)}
                      </p>
                    </div>
                  </div>
                ) : (
                  <p className="px-6 py-20 text-center text-[14px] text-ink-muted">
                    Select an item.
                  </p>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
