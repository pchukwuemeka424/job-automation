"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  ChevronDown,
  ExternalLink,
  FileText,
  ListChecks,
  MapPin,
  RefreshCw,
  Search,
  Sparkles,
  X,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ErrorBanner } from "@/components/ui";
import { jobsApi } from "@/lib/api";
import { useLiveRefresh } from "@/lib/useLiveRefresh";
import { cn, formatDate } from "@/lib/utils";

type Breakdown = {
  skills_alignment: number;
  qualification_alignment: number;
  experience_alignment: number;
  location_alignment: number;
  salary_alignment: number;
  industry_relevance: number;
  overall_score: number;
};

type Eligibility = {
  meets_mandatory: boolean;
  warnings: string[];
  blocking_issues: string[];
  right_to_work_checked: boolean;
  sponsorship_checked: boolean;
};

type Job = {
  id: string;
  title: string;
  employer_name: string;
  location: string;
  provider: string;
  application_url: string;
  remote_type?: string;
  employment_type?: string;
  salary_raw?: string;
  description?: string;
};

type Match = {
  id: string;
  job_id: string;
  match_score: number;
  recommendation: string;
  explanation: string;
  missing_requirements: string[];
  strengths: string[];
  breakdown: Breakdown;
  eligibility: Eligibility;
  created_at: string;
  job?: Job;
};

type RecFilter = "all" | "APPLY" | "REVIEW";

const BREAKDOWN_LABELS: { key: keyof Breakdown; label: string }[] = [
  { key: "skills_alignment", label: "Skills" },
  { key: "experience_alignment", label: "Experience" },
  { key: "qualification_alignment", label: "Qualifications" },
  { key: "location_alignment", label: "Location" },
  { key: "salary_alignment", label: "Salary" },
  { key: "industry_relevance", label: "Industry" },
];

function scorePct(score: number) {
  const pct = score <= 1 ? score * 100 : score;
  return Math.round(pct);
}

function recStyle(rec: string) {
  const r = rec.toUpperCase();
  if (r === "APPLY") return "bg-emerald-50 text-emerald-700";
  if (r === "REVIEW") return "bg-[#fff4e5] text-[#b45309]";
  if (r === "REJECT") return "bg-[#fdecec] text-[#b42318]";
  return "bg-[#f4f6f8] text-ink-secondary";
}

function scoreTone(pct: number) {
  if (pct >= 80) return "text-emerald-700";
  if (pct >= 60) return "text-[#b45309]";
  return "text-ink-secondary";
}

export default function MatchesPage() {
  const [items, setItems] = useState<Match[]>([]);
  const [selected, setSelected] = useState<Match | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [q, setQ] = useState("");
  const [recFilter, setRecFilter] = useState<RecFilter>("all");
  const [minScore, setMinScore] = useState(0);
  const [rematching, setRematching] = useState(false);

  async function load(silent = false) {
    if (!silent) {
      setLoading(true);
      setError("");
    }
    try {
      const data = (await jobsApi.matches({ page_size: 100 })) as {
        items: Match[];
        total: number;
        rematching?: boolean;
      };
      setRematching(Boolean(data.rematching));
      const sorted = [...data.items].sort((a, b) => {
        const diff = scorePct(b.match_score) - scorePct(a.match_score);
        if (diff !== 0) return diff;
        return (a.job?.title || "").localeCompare(b.job?.title || "");
      });
      setItems(sorted);
      setSelected((prev) => {
        if (!sorted.length) return null;
        if (prev && sorted.some((m) => m.id === prev.id)) {
          return sorted.find((m) => m.id === prev.id) || sorted[0];
        }
        return sorted[0];
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load matches");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  useLiveRefresh(() => load(true), { intervalMs: 5000 });

  const stats = useMemo(() => {
    const apply = items.filter((m) => m.recommendation.toUpperCase() === "APPLY").length;
    const review = items.filter((m) => m.recommendation.toUpperCase() === "REVIEW").length;
    const avg =
      items.length === 0
        ? 0
        : Math.round(
            items.reduce((sum, m) => sum + scorePct(m.match_score), 0) / items.length
          );
    return { total: items.length, apply, review, avg };
  }, [items]);

  const filtered = useMemo(() => {
    const query = q.trim().toLowerCase();
    return items.filter((m) => {
      if (recFilter !== "all" && m.recommendation.toUpperCase() !== recFilter) {
        return false;
      }
      const pct = scorePct(m.match_score);
      if (pct < minScore) return false;
      if (!query) return true;
      const hay =
        `${m.job?.title || ""} ${m.job?.employer_name || ""} ${m.explanation || ""}`.toLowerCase();
      return hay.includes(query);
    });
  }, [items, q, minScore, recFilter]);

  useEffect(() => {
    if (!filtered.length) {
      setSelected(null);
      return;
    }
    if (!selected || !filtered.some((m) => m.id === selected.id)) {
      setSelected(filtered[0]);
    }
  }, [filtered, selected]);

  async function rejectMatch(match: Match) {
    setBusy(`reject:${match.id}`);
    setError("");
    try {
      await jobsApi.reject(match.job_id);
      setItems((prev) => prev.filter((m) => m.id !== match.id));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to reject match");
    } finally {
      setBusy("");
    }
  }

  async function prepareMatch(match: Match) {
    setBusy(`prepare:${match.id}`);
    setError("");
    try {
      await jobsApi.prepareMatch(match.id);
      window.location.href = "/review";
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to prepare application");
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
        <span className="text-ink-secondary">Matched Jobs</span>
      </div>

      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#f3eefc] text-[#6b4aa8]">
              <ListChecks className="h-4 w-4" />
            </div>
            <h1 className="text-[26px] font-semibold leading-tight tracking-[-0.02em] text-slate-900">
              Matched Jobs
            </h1>
          </div>
          <p className="mt-2 max-w-2xl text-[14px] leading-relaxed text-ink-secondary">
            AI suitability scores against your verified profile. Prepare applications or reject
            roles that are not a fit.
          </p>
        </div>
        <button
          type="button"
          onClick={() => load()}
          disabled={loading}
          className="inline-flex h-10 shrink-0 items-center gap-2 self-start rounded-xl bg-white px-3.5 text-sm font-semibold text-slate-900 shadow-tile ring-1 ring-black/[0.04] transition hover:bg-[#f8f9fb] disabled:opacity-60 sm:self-auto"
        >
          <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} />
          Refresh
        </button>
      </div>

      <ErrorBanner message={error} />

      {rematching && (
        <div className="mb-5 flex items-center gap-2.5 rounded-2xl border border-[#dbe6f7] bg-[#f3f7fd] px-4 py-3 text-[13px] font-medium text-[#175cd3]">
          <RefreshCw className="h-4 w-4 animate-spin" />
          Re-matching jobs against your updated CV and preferences... New matches appear here as
          they are scored.
        </div>
      )}

      <div className="mb-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[
          { label: "Total matches", value: stats.total },
          { label: "Recommended apply", value: stats.apply },
          { label: "Needs review", value: stats.review },
          {
            label: "Avg. match score",
            value: items.length ? `${stats.avg}%` : "—",
          },
        ].map((s) => (
          <div
            key={s.label}
            className="rounded-2xl bg-white px-4 py-3.5 border border-line shadow-tile"
          >
            <p className="text-[11px] font-medium text-ink-muted">{s.label}</p>
            <p className="mt-1 text-[1.75rem] font-semibold tabular-nums tracking-tight text-slate-900">
              {s.value}
            </p>
          </div>
        ))}
      </div>

      <div className="mb-5 flex flex-col gap-3 lg:flex-row lg:items-center">
        <div className="relative min-w-0 flex-1">
          <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-muted" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search title, employer, explanation…"
            className="h-11 w-full rounded-xl bg-white pl-10 pr-10 text-sm text-slate-900 shadow-tile ring-1 ring-inset ring-line placeholder:text-ink-muted focus:outline-none focus:ring-2 focus:ring-[#2557e6]/25"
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

        <div className="flex items-center gap-1 rounded-xl bg-white p-1 border border-line shadow-tile">
          {(
            [
              { id: "all", label: "All" },
              { id: "APPLY", label: "Apply" },
              { id: "REVIEW", label: "Review" },
            ] as const
          ).map((f) => (
            <button
              key={f.id}
              type="button"
              onClick={() => setRecFilter(f.id)}
              className={cn(
                "rounded-lg px-3.5 py-2 text-[12px] font-semibold transition",
                recFilter === f.id
                  ? "bg-[#2557e6] text-white"
                  : "text-ink-secondary hover:bg-[#f4f6f8] hover:text-slate-900"
              )}
            >
              {f.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2 rounded-xl bg-white px-3 py-2 border border-line shadow-tile">
          <label className="whitespace-nowrap text-[12px] font-medium text-ink-secondary">
            Min score
          </label>
          <div className="relative">
            <select
              value={minScore}
              onChange={(e) => setMinScore(Number(e.target.value))}
              className="h-8 appearance-none rounded-lg bg-[#f4f6f8] py-1 pl-2.5 pr-7 text-sm font-semibold text-slate-900 focus:outline-none"
            >
              <option value={0}>Any</option>
              <option value={50}>50%+</option>
              <option value={70}>70%+</option>
              <option value={80}>80%+</option>
              <option value={90}>90%+</option>
            </select>
            <ChevronDown className="pointer-events-none absolute right-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-ink-muted" />
          </div>
        </div>
      </div>

      {loading && !items.length ? (
        <div className="flex h-72 items-center justify-center rounded-2xl bg-white text-sm text-ink-secondary border border-line shadow-tile">
          Loading matches…
        </div>
      ) : !items.length ? (
        <div className="rounded-2xl bg-white px-6 py-16 text-center border border-line shadow-tile">
          <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-[#f3eefc] text-[#6b4aa8]">
            <Sparkles className="h-5 w-5" />
          </div>
          <h2 className="text-base font-semibold text-slate-900">No matches yet</h2>
          <p className="mx-auto mt-2 max-w-md text-sm text-ink-secondary">
            Configure job preferences and start Autopilot. Matching runs when new vacancies are
            discovered.
          </p>
          <div className="mt-6 flex flex-wrap items-center justify-center gap-2">
            <Link
              href="/preferences"
              className="inline-flex h-10 items-center rounded-xl bg-[#2557e6] px-4 text-sm font-semibold text-white hover:bg-[#1d46cc]"
            >
              Job Preferences
            </Link>
            <Link
              href="/autopilot"
              className="inline-flex h-10 items-center rounded-xl bg-white px-4 text-sm font-semibold text-slate-900 ring-1 ring-inset ring-[#d9dde3] hover:bg-[#f8f9fb]"
            >
              Open Autopilot
            </Link>
          </div>
        </div>
      ) : !filtered.length ? (
        <div className="rounded-2xl bg-white px-6 py-14 text-center text-sm text-ink-secondary border border-line shadow-tile">
          No matches for the current filters.
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[minmax(300px,0.92fr)_minmax(0,1.28fr)]">
          <div className="overflow-hidden rounded-2xl bg-white border border-line shadow-tile">
            <div className="flex items-center justify-between border-b border-[#eef0f3] px-4 py-3">
              <p className="text-[13px] font-semibold text-slate-900">
                {filtered.length} match{filtered.length === 1 ? "" : "es"}
              </p>
              <p className="text-[11px] text-ink-muted">Highest score first</p>
            </div>
            <ul className="max-h-[72vh] divide-y divide-[#eef0f3] overflow-y-auto">
              {filtered.map((m) => {
                const active = selected?.id === m.id;
                const pct = scorePct(m.match_score);
                return (
                  <li key={m.id}>
                    <button
                      type="button"
                      onClick={() => setSelected(m)}
                      className={cn(
                        "relative w-full px-4 py-3.5 text-left transition",
                        active ? "bg-[#f5f0ff]" : "hover:bg-[#f8f9fb]"
                      )}
                    >
                      {active && (
                        <span className="absolute inset-y-0 left-0 w-1 rounded-r-full bg-[#6b4aa8]" />
                      )}
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <p className="truncate text-[13px] font-semibold text-slate-900">
                            {m.job?.title || "Job"}
                          </p>
                          <p className="mt-0.5 truncate text-[12px] text-ink-secondary">
                            {m.job?.employer_name}
                            {m.job?.location ? ` · ${m.job.location}` : ""}
                          </p>
                        </div>
                        <div className="shrink-0 text-right">
                          <p className={cn("text-sm font-semibold tabular-nums", scoreTone(pct))}>
                            {pct}%
                          </p>
                          <span
                            className={cn(
                              "mt-1 inline-flex rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide",
                              recStyle(m.recommendation)
                            )}
                          >
                            {m.recommendation}
                          </span>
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
                        "rounded-full px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide",
                        recStyle(selected.recommendation)
                      )}
                    >
                      {selected.recommendation}
                    </span>
                    <span
                      className={cn(
                        "rounded-full bg-[#f4f6f8] px-2.5 py-0.5 text-[11px] font-semibold tabular-nums",
                        scoreTone(scorePct(selected.match_score))
                      )}
                    >
                      {scorePct(selected.match_score)}% match
                    </span>
                  </div>
                  <h2 className="text-[1.35rem] font-semibold leading-snug tracking-tight text-slate-900">
                    {selected.job?.title || "Job"}
                  </h2>
                  <div className="mt-2.5 flex flex-col gap-1.5 text-sm text-ink-secondary">
                    <span className="inline-flex items-center gap-1.5">
                      <Building2 className="h-3.5 w-3.5 text-ink-muted" />
                      {selected.job?.employer_name || "—"}
                    </span>
                    {selected.job?.location && (
                      <span className="inline-flex items-center gap-1.5">
                        <MapPin className="h-3.5 w-3.5 text-ink-muted" />
                        {selected.job.location}
                      </span>
                    )}
                  </div>
                </div>

                {selected.explanation && (
                  <p className="rounded-xl bg-[#f8f9fb] px-4 py-3 text-sm leading-relaxed text-ink-secondary">
                    {selected.explanation}
                  </p>
                )}

                <div>
                  <p className="mb-3 text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                    Score breakdown
                  </p>
                  <div className="space-y-2.5">
                    {BREAKDOWN_LABELS.map(({ key, label }) => {
                      const pct = scorePct(selected.breakdown?.[key] ?? 0);
                      return (
                        <div key={key}>
                          <div className="mb-1 flex items-center justify-between text-[12px]">
                            <span className="font-medium text-ink-secondary">{label}</span>
                            <span className="font-semibold tabular-nums text-slate-900">{pct}%</span>
                          </div>
                          <div className="h-1.5 overflow-hidden rounded-full bg-[#eef1f4]">
                            <div
                              className="h-full rounded-full bg-[#2557e6]"
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>

                {!!selected.strengths?.length && (
                  <div>
                    <p className="mb-2.5 text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                      Strengths
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {selected.strengths.map((s) => (
                        <span
                          key={s}
                          className="inline-flex items-center gap-1 rounded-lg bg-[#eff4ff] px-2.5 py-1 text-[11px] font-medium text-emerald-700"
                        >
                          <CheckCircle2 className="h-3 w-3" />
                          {s}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {!!selected.missing_requirements?.length && (
                  <div>
                    <p className="mb-2.5 text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                      Gaps
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {selected.missing_requirements.map((s) => (
                        <span
                          key={s}
                          className="inline-flex items-center gap-1 rounded-lg bg-[#fff4e5] px-2.5 py-1 text-[11px] font-medium text-[#b45309]"
                        >
                          <AlertTriangle className="h-3 w-3" />
                          {s}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {(!!selected.eligibility?.blocking_issues?.length ||
                  !!selected.eligibility?.warnings?.length) && (
                  <div className="rounded-xl border border-[#f5d9a8] bg-[#fff8eb] px-4 py-3">
                    {selected.eligibility.blocking_issues?.map((issue) => (
                      <p key={issue} className="text-[13px] text-[#92400e]">
                        Blocking: {issue}
                      </p>
                    ))}
                    {selected.eligibility.warnings?.map((w) => (
                      <p key={w} className="text-[13px] text-[#92400e]">
                        Warning: {w}
                      </p>
                    ))}
                  </div>
                )}

                <div className="flex flex-wrap gap-2.5">
                  <button
                    type="button"
                    onClick={() => prepareMatch(selected)}
                    disabled={!!busy || !!selected.eligibility?.blocking_issues?.length}
                    className="inline-flex h-10 items-center gap-2 rounded-xl bg-[#2557e6] px-4 text-sm font-semibold text-white transition hover:bg-[#1d46cc] disabled:opacity-60"
                  >
                    <FileText className="h-3.5 w-3.5" />
                    {busy === `prepare:${selected.id}` ? "Preparing…" : "Prepare application"}
                  </button>
                  {selected.job?.application_url && (
                    <a
                      href={selected.job.application_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex h-10 items-center gap-2 rounded-xl bg-white px-4 text-sm font-semibold text-slate-900 ring-1 ring-inset ring-[#d9dde3] transition hover:bg-[#f8f9fb]"
                    >
                      View posting
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                  )}
                  <button
                    type="button"
                    onClick={() => rejectMatch(selected)}
                    disabled={!!busy}
                    className="inline-flex h-10 items-center rounded-xl px-3 text-sm font-semibold text-[#b42318] transition hover:bg-[#fef2f2] disabled:opacity-60"
                  >
                    {busy === `reject:${selected.id}` ? "Rejecting…" : "Reject"}
                  </button>
                </div>

                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 pt-1 text-[12px] text-ink-muted">
                  <span>Matched {formatDate(selected.created_at)}</span>
                  <Link href="/review" className="font-semibold text-[#2557e6] hover:underline">
                    Open review queue
                  </Link>
                </div>
              </div>
            ) : (
              <p className="py-16 text-center text-sm text-ink-secondary">
                Select a match to view details.
              </p>
            )}
          </div>
        </div>
      )}
    </AppShell>
  );
}
