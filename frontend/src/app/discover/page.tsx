"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  Bookmark,
  Briefcase,
  Building2,
  Banknote,
  Check,
  ChevronDown,
  Clock3,
  ExternalLink,
  MapPin,
  Laptop,
  RefreshCw,
  Search,
  Send,
  X,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ErrorBanner } from "@/components/ui";
import { jobsApi } from "@/lib/api";
import { useLiveRefresh } from "@/lib/useLiveRefresh";
import { cn, formatDate } from "@/lib/utils";

type Job = {
  id: string;
  title: string;
  employer_name: string;
  location: string;
  locations: string[];
  salary_raw: string;
  salary_min?: number;
  salary_max?: number;
  salary_currency: string;
  description: string;
  provider: string;
  application_url: string;
  remote_type: string;
  employment_type: string;
  departments: string[];
  discovered_at: string;
  posted_at?: string;
};

type Match = {
  id: string;
  job_id: string;
  match_score: number;
};

type SortMode = "newest" | "oldest" | "title";

function salaryLabel(job: Job) {
  if (job.salary_raw) return job.salary_raw;
  if (job.salary_min || job.salary_max) {
    const currency = job.salary_currency || "£";
    const min = job.salary_min?.toLocaleString() ?? "?";
    const max = job.salary_max?.toLocaleString() ?? "?";
    return `${currency}${min} – ${currency}${max}`;
  }
  return null;
}

function providerLabel(provider: string) {
  const p = provider.toLowerCase();
  if (p === "adzuna") return "Adzuna";
  return provider.charAt(0).toUpperCase() + provider.slice(1);
}

function companyInitials(name: string) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() || "")
    .join("");
}

function scorePct(score?: number) {
  if (score == null) return null;
  return Math.round(score <= 1 ? score * 100 : score);
}

function formatPosted(value?: string) {
  if (!value) return null;
  return new Date(value).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

function relativeUpdated(iso?: string | null) {
  if (!iso) return "Just now";
  const mins = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (mins < 1) return "Just now";
  if (mins === 1) return "1 min ago";
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.round(mins / 60);
  return `${hours} hour${hours === 1 ? "" : "s"} ago`;
}

function extractRequirements(description: string) {
  const bulletLines = description
    .split("\n")
    .map((l) => l.trim())
    .filter((l) => /^[-•]/.test(l))
    .map((l) => l.replace(/^[-•]\s*/, ""))
    .filter((l) => l.length > 12);
  if (bulletLines.length >= 2) return bulletLines.slice(0, 5);

  const lines = description
    .split(/\n|•|- /)
    .map((l) => l.trim())
    .filter((l) => l.length > 20 && l.length < 160);
  if (lines.length >= 2) return lines.slice(0, 5);

  const sentences = description
    .split(/(?<=\.)\s+/)
    .map((s) => s.trim())
    .filter((s) => s.length > 25);
  return sentences.slice(0, 4);
}

export default function JobsPage() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [matches, setMatches] = useState<Match[]>([]);
  const [q, setQ] = useState("");
  const [location, setLocation] = useState("all");
  const [workType, setWorkType] = useState("all");
  const [sponsorship, setSponsorship] = useState<"all" | "offered">("all");
  const [sort, setSort] = useState<SortMode>("newest");
  const [selected, setSelected] = useState<Job | null>(null);
  const [error, setError] = useState("");
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [savedIds, setSavedIds] = useState<Set<string>>(new Set());
  const [lastLoadedAt, setLastLoadedAt] = useState<string | null>(null);

  async function load(silent = false) {
    if (!silent) {
      setLoading(true);
      setError("");
    }
    try {
      const [jobsData, matchesData] = await Promise.all([
        jobsApi.list({
          page_size: 100,
          sponsorship: sponsorship === "offered" ? "offered" : undefined,
        }) as Promise<{ items: Job[]; total: number }>,
        jobsApi.matches({ page_size: 100 }) as Promise<{ items: Match[] }>,
      ]);
      setJobs(jobsData.items);
      setTotal(jobsData.total);
      setMatches(matchesData.items || []);
      setLastLoadedAt(new Date().toISOString());
      setSelected((prev) => {
        if (!jobsData.items.length) return null;
        if (prev && jobsData.items.some((j) => j.id === prev.id)) {
          return jobsData.items.find((j) => j.id === prev.id) || jobsData.items[0];
        }
        return jobsData.items[0];
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load jobs");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    try {
      const raw = localStorage.getItem("careeros_saved_jobs");
      if (raw) setSavedIds(new Set(JSON.parse(raw) as string[]));
    } catch {
      /* ignore */
    }
  }, []);

  // Reload from the server whenever the sponsorship filter changes.
  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sponsorship]);

  useLiveRefresh(() => load(true), { intervalMs: 5000 });

  const matchByJob = useMemo(() => {
    const map = new Map<string, Match>();
    for (const m of matches) map.set(m.job_id, m);
    return map;
  }, [matches]);

  const locations = useMemo(() => {
    const set = new Set<string>();
    jobs.forEach((j) => {
      if (j.location) set.add(j.location);
    });
    return Array.from(set).sort();
  }, [jobs]);

  const workTypes = useMemo(() => {
    const set = new Set<string>();
    jobs.forEach((j) => {
      if (j.remote_type) set.add(j.remote_type);
      if (j.employment_type) set.add(j.employment_type);
    });
    return Array.from(set).sort();
  }, [jobs]);

  const counts = useMemo(() => {
    const withSalary = jobs.filter((j) => j.salary_min || j.salary_max || j.salary_raw).length;
    const flexible = jobs.filter((j) =>
      ["remote", "hybrid"].includes((j.remote_type || "").toLowerCase())
    ).length;
    return { total, withSalary, flexible };
  }, [jobs, total]);

  const filtered = useMemo(() => {
    const query = q.trim().toLowerCase();
    let list = jobs.filter((j) => {
      if (location !== "all" && j.location !== location) return false;
      if (workType !== "all") {
        const wt = workType.toLowerCase();
        if (
          j.remote_type.toLowerCase() !== wt &&
          j.employment_type.toLowerCase() !== wt
        ) {
          return false;
        }
      }
      if (!query) return true;
      const hay = `${j.title} ${j.employer_name} ${j.location} ${j.description}`.toLowerCase();
      return hay.includes(query);
    });

    list = [...list].sort((a, b) => {
      if (sort === "title") return a.title.localeCompare(b.title);
      const at = new Date(a.discovered_at).getTime();
      const bt = new Date(b.discovered_at).getTime();
      return sort === "newest" ? bt - at : at - bt;
    });
    return list;
  }, [jobs, q, location, workType, sort]);

  useEffect(() => {
    if (!filtered.length) {
      setSelected(null);
      return;
    }
    if (!selected || !filtered.some((j) => j.id === selected.id)) {
      setSelected(filtered[0]);
    }
  }, [filtered, selected]);

  function toggleSave(jobId: string) {
    setSavedIds((prev) => {
      const next = new Set(prev);
      if (next.has(jobId)) next.delete(jobId);
      else next.add(jobId);
      localStorage.setItem("careeros_saved_jobs", JSON.stringify([...next]));
      return next;
    });
  }

  async function prepareSelected() {
    if (!selected) return;
    const match = matchByJob.get(selected.id);
    if (!match) {
      setError("No match score yet for this role. Run Autopilot matching first, or open Matched Jobs.");
      return;
    }
    setBusy("prepare");
    setError("");
    try {
      await jobsApi.prepareMatch(match.id);
      window.location.href = "/review";
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to prepare application");
      setBusy("");
    }
  }

  const requirements = selected ? extractRequirements(selected.description || "") : [];

  return (
    <AppShell>
      <div className="mb-1.5 flex items-center gap-1.5 text-[12px] text-ink-muted">
        <Link href="/overview" className="hover:text-ink-secondary">
          Home
        </Link>
        <span className="text-ink-muted/70">/</span>
        <span className="text-ink-secondary">Discover Jobs</span>
      </div>

      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-[26px] font-semibold leading-tight tracking-[-0.02em] text-slate-900">
            Discover Jobs
          </h1>
          <p className="mt-2 max-w-2xl text-[14px] leading-relaxed text-ink-secondary">
            Live UK vacancies from Adzuna, searched using the job titles in your preferences.
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-3 self-start sm:self-auto">
          <span className="text-[12px] text-ink-muted">
            Last updated {relativeUpdated(lastLoadedAt)}
          </span>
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

      {/* Stats */}
      <div className="mb-5 grid gap-3 md:grid-cols-3">
        {[
          {
            label: "Total Discovered",
            value: counts.total,
            icon: Briefcase,
            iconBg: "bg-[#eff4ff] text-[#2557e6]",
          },
          {
            label: "With salary listed",
            value: counts.withSalary,
            icon: Banknote,
            iconBg: "bg-emerald-50 text-emerald-700",
          },
          {
            label: "Remote or hybrid",
            value: counts.flexible,
            icon: Laptop,
            iconBg: "bg-[#eff4ff] text-[#2557e6]",
          },
        ].map((card) => {
          const Icon = card.icon;
          return (
            <div
              key={card.label}
              className="rounded-2xl bg-white p-4 border border-line shadow-tile"
            >
              <div className="flex items-start justify-between gap-3">
                <div className={cn("flex h-10 w-10 items-center justify-center rounded-xl", card.iconBg)}>
                  <Icon className="h-4 w-4" />
                </div>
              </div>
              <p className="mt-3 text-[12px] font-medium text-ink-muted">{card.label}</p>
              <p className="mt-1 text-[1.75rem] font-semibold tabular-nums tracking-tight text-slate-900">
                {card.value}
              </p>
            </div>
          );
        })}
      </div>

      {/* Search + filters */}
      <div className="mb-5 flex flex-col gap-3 rounded-2xl bg-white p-3 border border-line shadow-tile lg:flex-row lg:items-center">
        <div className="relative min-w-0 flex-1">
          <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-muted" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && load()}
            placeholder="Search by job title, company or keyword..."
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


        <div className="relative">
          <select
            value={location}
            onChange={(e) => setLocation(e.target.value)}
            className="h-11 appearance-none rounded-xl bg-[#f4f6f8] py-2 pl-3 pr-9 text-sm font-medium text-slate-900 focus:outline-none"
          >
            <option value="all">All Locations</option>
            {locations.map((loc) => (
              <option key={loc} value={loc}>
                {loc}
              </option>
            ))}
          </select>
          <ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-muted" />
        </div>

        <div className="relative">
          <select
            value={sponsorship}
            onChange={(e) => setSponsorship(e.target.value as "all" | "offered")}
            className="h-11 appearance-none rounded-xl bg-[#f4f6f8] py-2 pl-3 pr-9 text-sm font-medium text-slate-900 focus:outline-none"
          >
            <option value="all">All jobs</option>
            <option value="offered">Sponsorship offered</option>
          </select>
          <ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-muted" />
        </div>

        <div className="relative">
          <select
            value={workType}
            onChange={(e) => setWorkType(e.target.value)}
            className="h-11 appearance-none rounded-xl bg-[#f4f6f8] py-2 pl-3 pr-9 text-sm font-medium text-slate-900 focus:outline-none"
          >
            <option value="all">All Work Types</option>
            {workTypes.map((wt) => (
              <option key={wt} value={wt}>
                {wt}
              </option>
            ))}
          </select>
          <ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-muted" />
        </div>

        <button
          type="button"
          onClick={() => load()}
          className="inline-flex h-11 items-center justify-center rounded-xl bg-[#2557e6] px-5 text-sm font-semibold text-white transition hover:bg-[#1d46cc]"
        >
          Search
        </button>
      </div>

      {loading && !jobs.length ? (
        <div className="flex h-72 items-center justify-center rounded-2xl bg-white text-sm text-ink-secondary ring-1 ring-black/[0.03]">
          Loading jobs…
        </div>
      ) : !jobs.length ? (
        <div className="rounded-2xl bg-white px-6 py-16 text-center ring-1 ring-black/[0.03]">
          <h2 className="text-base font-semibold text-slate-900">No jobs discovered yet</h2>
          <p className="mx-auto mt-2 max-w-md text-sm text-ink-secondary">
            Add job titles in Job preferences, then start Autopilot to search Adzuna.
          </p>
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[minmax(320px,0.92fr)_minmax(0,1.28fr)]">
          {/* List */}
          <div className="overflow-hidden rounded-2xl bg-white border border-line shadow-tile">
            <div className="flex items-center justify-between border-b border-[#eef0f3] px-4 py-3">
              <p className="text-[13px] font-semibold text-slate-900">
                {filtered.length} job{filtered.length === 1 ? "" : "s"}
              </p>
              <div className="relative">
                <select
                  value={sort}
                  onChange={(e) => setSort(e.target.value as SortMode)}
                  className="appearance-none rounded-lg bg-transparent py-1 pl-2 pr-7 text-[12px] font-semibold text-ink-secondary focus:outline-none"
                >
                  <option value="newest">Sort: Newest</option>
                  <option value="oldest">Sort: Oldest</option>
                  <option value="title">Sort: Title</option>
                </select>
                <ChevronDown className="pointer-events-none absolute right-1 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-ink-muted" />
              </div>
            </div>

            {!filtered.length ? (
              <p className="px-4 py-12 text-center text-sm text-ink-secondary">
                No jobs match your filters.
              </p>
            ) : (
              <ul className="max-h-[72vh] divide-y divide-[#eef0f3] overflow-y-auto">
                {filtered.map((job) => {
                  const active = selected?.id === job.id;
                  const score = scorePct(matchByJob.get(job.id)?.match_score);
                  return (
                    <li key={job.id}>
                      <button
                        type="button"
                        onClick={() => setSelected(job)}
                        className={cn(
                          "relative w-full px-4 py-3.5 text-left transition",
                          active ? "bg-[#eff4ff]" : "hover:bg-[#f8f9fb]"
                        )}
                      >
                        {active && (
                          <span className="absolute inset-y-0 left-0 w-1 rounded-r-full bg-[#2557e6]" />
                        )}
                        <div className="flex items-start gap-3">
                          <div
                            className={cn(
                              "flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-[11px] font-bold",
                              job.employer_name.toLowerCase() === "vercel"
                                ? "bg-black text-white"
                                : "bg-[#f4f6f8] text-slate-900"
                            )}
                          >
                            {companyInitials(job.employer_name)}
                          </div>
                          <div className="min-w-0 flex-1">
                            <div className="flex items-start justify-between gap-2">
                              <div className="min-w-0">
                                <p className="truncate text-[13px] font-semibold text-slate-900">
                                  {job.title}
                                </p>
                                <p className="mt-0.5 truncate text-[12px] text-ink-secondary">
                                  {job.employer_name}
                                  {job.location ? ` · ${job.location}` : ""}
                                </p>
                              </div>
                              <span
                                className={cn(
                                  "shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold",
                                  "bg-[#eff4ff] text-[#2557e6]"
                                )}
                              >
                                {providerLabel(job.provider)}
                              </span>
                            </div>
                            <div className="mt-2 flex flex-wrap items-center gap-1.5">
                              {job.remote_type && (
                                <span className="rounded-md bg-white/80 px-1.5 py-0.5 text-[10px] font-medium capitalize text-ink-secondary ring-1 ring-line">
                                  {job.remote_type}
                                </span>
                              )}
                              {job.employment_type && (
                                <span className="rounded-md bg-white/80 px-1.5 py-0.5 text-[10px] font-medium capitalize text-ink-secondary ring-1 ring-line">
                                  {job.employment_type}
                                </span>
                              )}
                              {score != null && (
                                <span className="ml-auto text-[11px] font-semibold text-[#2557e6]">
                                  {score}% Match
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
            )}
          </div>

          {/* Detail */}
          <div className="rounded-2xl bg-white p-6 border border-line shadow-tile lg:sticky lg:top-6 lg:h-fit">
            {selected ? (
              <div className="space-y-5">
                <div className="flex items-start justify-between gap-3">
                  <div className="flex min-w-0 items-start gap-3.5">
                    <div
                      className={cn(
                        "flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl text-sm font-bold",
                        selected.employer_name.toLowerCase() === "vercel"
                          ? "bg-black text-white"
                          : "bg-[#f4f6f8] text-slate-900"
                      )}
                    >
                      {companyInitials(selected.employer_name)}
                    </div>
                    <div className="min-w-0">
                      <h2 className="text-[1.25rem] font-semibold leading-snug tracking-tight text-slate-900">
                        {selected.title}
                      </h2>
                      <p className="mt-1.5 text-sm text-ink-secondary">
                        <span className="inline-flex items-center gap-1.5">
                          <Building2 className="h-3.5 w-3.5 text-ink-muted" />
                          {selected.employer_name}
                        </span>
                        {selected.location && (
                          <>
                            <span className="mx-1.5 text-ink-muted">·</span>
                            <span className="inline-flex items-center gap-1.5">
                              <MapPin className="h-3.5 w-3.5 text-ink-muted" />
                              {selected.location}
                            </span>
                          </>
                        )}
                      </p>
                    </div>
                  </div>
                  <span
                    className={cn(
                      "shrink-0 rounded-full px-2.5 py-0.5 text-[11px] font-semibold",
                      "bg-[#eff4ff] text-[#2557e6]"
                    )}
                  >
                    {providerLabel(selected.provider)}
                  </span>
                </div>

                <div className="flex flex-wrap items-center gap-2 text-[12px] text-ink-secondary">
                  {selected.employment_type && (
                    <span className="inline-flex items-center gap-1.5 rounded-lg bg-[#f4f6f8] px-2.5 py-1.5 capitalize">
                      <Briefcase className="h-3.5 w-3.5" />
                      {selected.employment_type}
                    </span>
                  )}
                  {selected.remote_type && (
                    <span className="inline-flex items-center gap-1.5 rounded-lg bg-[#f4f6f8] px-2.5 py-1.5 capitalize">
                      <MapPin className="h-3.5 w-3.5" />
                      {selected.remote_type}
                    </span>
                  )}
                  {salaryLabel(selected) && (
                    <span className="inline-flex items-center gap-1.5 rounded-lg bg-[#f4f6f8] px-2.5 py-1.5 font-medium text-slate-900">
                      {salaryLabel(selected)}
                    </span>
                  )}
                  {formatPosted(selected.posted_at || selected.discovered_at) && (
                    <span className="inline-flex items-center gap-1.5 rounded-lg bg-[#f4f6f8] px-2.5 py-1.5">
                      <Clock3 className="h-3.5 w-3.5" />
                      {formatPosted(selected.posted_at || selected.discovered_at)}
                    </span>
                  )}
                </div>

                <div className="flex flex-wrap gap-2.5">
                  <button
                    type="button"
                    onClick={prepareSelected}
                    disabled={busy === "prepare"}
                    className="inline-flex h-10 items-center gap-2 rounded-xl bg-[#2557e6] px-4 text-sm font-semibold text-white transition hover:bg-[#1d46cc] disabled:opacity-60"
                  >
                    <Send className="h-3.5 w-3.5" />
                    {busy === "prepare" ? "Preparing…" : "Prepare Application"}
                  </button>
                  {selected.application_url && (
                    <a
                      href={selected.application_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex h-10 items-center gap-2 rounded-xl bg-white px-4 text-sm font-semibold text-slate-900 ring-1 ring-inset ring-[#d9dde3] transition hover:bg-[#f8f9fb]"
                    >
                      View Posting
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                  )}
                  <button
                    type="button"
                    onClick={() => toggleSave(selected.id)}
                    className={cn(
                      "inline-flex h-10 items-center gap-2 rounded-xl px-4 text-sm font-semibold ring-1 ring-inset transition",
                      savedIds.has(selected.id)
                        ? "bg-[#eff4ff] text-[#2557e6] ring-[#cfdcfd]"
                        : "bg-white text-slate-900 ring-[#d9dde3] hover:bg-[#f8f9fb]"
                    )}
                  >
                    <Bookmark
                      className={cn("h-3.5 w-3.5", savedIds.has(selected.id) && "fill-current")}
                    />
                    {savedIds.has(selected.id) ? "Saved" : "Save"}
                  </button>
                </div>

                <div>
                  <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                    Job Description
                  </p>
                  <p className="text-sm leading-relaxed text-ink-secondary">
                    {(selected.description || "No description available.")
                      .split(/\n+/)
                      .filter((line) => line.trim() && !line.trim().startsWith("-"))
                      .join(" ")
                      .trim() || selected.description}
                  </p>
                </div>

                {!!requirements.length && (
                  <div>
                    <p className="mb-2.5 text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                      Key Requirements
                    </p>
                    <ul className="space-y-2.5">
                      {requirements.map((req) => (
                        <li key={req} className="flex items-start gap-2.5 text-sm text-ink-secondary">
                          <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-[#eff4ff] text-[#2557e6]">
                            <Check className="h-2.5 w-2.5" strokeWidth={3} />
                          </span>
                          <span>{req.replace(/^[-•]\s*/, "")}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                <p className="pt-1 text-[12px] text-ink-muted">
                  Discovered {formatDate(selected.discovered_at)}
                </p>
              </div>
            ) : (
              <p className="py-16 text-center text-sm text-ink-secondary">
                Select a job to view details.
              </p>
            )}
          </div>
        </div>
      )}
    </AppShell>
  );
}
