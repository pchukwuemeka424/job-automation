"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  Calendar,
  Check,
  ChevronDown,
  Pause,
  Play,
  RefreshCw,
  Square,
  Zap,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ErrorBanner } from "@/components/ui";
import { autopilotApi } from "@/lib/api";
import { useLiveRefresh } from "@/lib/useLiveRefresh";
import { cn, formatDate } from "@/lib/utils";

type Status = {
  status: string;
  automation_mode: string;
  max_daily_applications: number;
  applications_today: number;
  auto_submit_enabled: boolean;
  min_match_score: number;
  last_discovery_at?: string;
  next_discovery_at?: string;
  last_error: string;
  jobs_processed_today: number;
  applications_submitted_total: number;
  emergency_stop: boolean;
  recent_tasks: Array<{
    id: string;
    agent: string;
    task_type: string;
    status: string;
    error?: string;
    started_at?: string;
    completed_at?: string;
  }>;
};

function formatRunTime(value?: string | null) {
  if (!value) return "—";
  const d = new Date(value);
  const today = new Date();
  const isToday =
    d.getFullYear() === today.getFullYear() &&
    d.getMonth() === today.getMonth() &&
    d.getDate() === today.getDate();
  const time = d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
  return isToday ? `Today, ${time}` : formatDate(value);
}

function formatTimeOnly(value?: string | null) {
  if (!value) return "";
  return new Date(value).toLocaleTimeString(undefined, {
    hour: "numeric",
    minute: "2-digit",
  });
}

function minutesUntil(value?: string | null) {
  if (!value) return null;
  const diff = new Date(value).getTime() - Date.now();
  if (diff <= 0) return "Due now";
  const mins = Math.round(diff / 60000);
  if (mins < 60) return `In ${mins} minute${mins === 1 ? "" : "s"}`;
  const hours = Math.round(mins / 60);
  return `In ${hours} hour${hours === 1 ? "" : "s"}`;
}

function taskTitle(task: Status["recent_tasks"][number]) {
  const type = (task.task_type || task.agent || "").toLowerCase();
  if (type.includes("discover")) return "Job discovery";
  if (type.includes("match")) return "Job matching";
  if (type.includes("tailor")) return "CV tailoring";
  if (type.includes("answer")) return "Application answers";
  if (type.includes("prepar") || type.includes("cv") || type.includes("cover")) {
    return "Application preparation";
  }
  if (type.includes("submit")) return "Application submission";
  if (type === "pipeline_run") return "Pipeline run";
  if (type === "notify") return "Telegram notifications";
  if (type === "poll_inbox") return "Response monitoring";
  return task.task_type || task.agent || "Agent task";
}

function taskDetail(task: Status["recent_tasks"][number]) {
  if (task.error) return task.error;
  const status = (task.status || "").toLowerCase();
  if (status === "running" || status === "in_progress") return "In progress…";
  if (status === "completed" || status === "success") return "Completed";
  if (status === "failed") return "Failed";
  if (status === "pending") return "Pending";
  return task.status.replace(/_/g, " ");
}

export default function AutopilotPage() {
  const [status, setStatus] = useState<Status | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [saved, setSaved] = useState(false);
  const [maxDaily, setMaxDaily] = useState(10);
  const [minScore, setMinScore] = useState(0.7);
  const [mode, setMode] = useState("hybrid");
  const [advancedOpen, setAdvancedOpen] = useState(false);

  async function refresh(silent = false) {
    const s = (await autopilotApi.status()) as Status;
    setStatus(s);
    if (!silent) {
      setMaxDaily(s.max_daily_applications);
      setMinScore(s.min_match_score);
      setMode(s.automation_mode);
    }
  }

  useEffect(() => {
    refresh().catch((e) => setError(e.message));
  }, []);

  useLiveRefresh(() => refresh(true), { intervalMs: 5000 });

  const isActive = status?.status === "running";
  const isPaused = status?.status === "paused";

  async function run(action: "start" | "pause" | "resume" | "stop") {
    if (
      (action === "start" || action === "resume") &&
      !window.confirm(
        "Autopilot will start fresh: current matches and applications not yet submitted " +
          "will be cleared and rebuilt from your current CV and preferences. " +
          "Submitted applications are kept. Continue?"
      )
    ) {
      return;
    }
    setBusy(action);
    setError("");
    try {
      const fn = {
        start: autopilotApi.start,
        pause: autopilotApi.pause,
        resume: autopilotApi.resume,
        stop: autopilotApi.stop,
      }[action];
      setStatus((await fn()) as Status);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed");
    } finally {
      setBusy("");
    }
  }

  async function saveSettings() {
    setBusy("settings");
    setError("");
    setSaved(false);
    try {
      setStatus(
        (await autopilotApi.updateSettings({
          max_daily_applications: maxDaily,
          min_match_score: minScore,
          automation_mode: mode,
          auto_submit_enabled: mode === "hybrid" || mode === "full_autopilot",
        })) as Status
      );
      setSaved(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Save failed");
    } finally {
      setBusy("");
    }
  }

  const activity = (status?.recent_tasks || []).slice(0, 8);

  return (
    <AppShell>
      <div className="mb-1 flex items-center gap-1.5 text-[12px] text-ink-muted">
        <Link href="/overview" className="hover:text-ink-secondary">
          Home
        </Link>
        <span>/</span>
        <span className="text-ink-secondary">Autopilot</span>
      </div>

      <div className="mb-5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
            <Zap className="h-4 w-4" strokeWidth={1.8} />
          </div>
          <h1 className="text-[26px] font-semibold tracking-[-0.02em] text-slate-900">
            Autopilot
          </h1>
        </div>
        <p className="mt-2 max-w-2xl text-[14px] text-ink-secondary">
          Your autonomous job application agent. Discovering opportunities, preparing
          applications and submitting them for you.
        </p>
      </div>

      <ErrorBanner message={error || status?.last_error || ""} />

      {/* Status banner */}
      <div className="mb-5 overflow-hidden rounded-2xl bg-midnight px-5 py-5 text-white md:px-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span
                className={cn(
                  "h-2 w-2 rounded-full",
                  isActive ? "bg-emerald-400 shadow-[0_0_0_3px_rgba(52,211,153,0.2)]" : "bg-amber-300"
                )}
              />
              <p className="text-[15px] font-semibold tracking-tight">
                {isActive
                  ? "Autopilot is Active"
                  : isPaused
                    ? "Autopilot is Paused"
                    : "Autopilot is Stopped"}
              </p>
            </div>
            <p className="mt-0.5 text-[13px] text-white/60">
              {isActive
                ? `Running continuously in the cloud. Last run ${formatRunTime(status?.last_discovery_at)}.`
                : isPaused
                  ? "Paused. Resume to continue discovering and preparing applications."
                  : "Start Autopilot to discover jobs and prepare applications in the background."}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-[13px] text-white/70">
            <div className="flex items-center gap-1.5">
              <Calendar className="h-3.5 w-3.5 text-white/40" />
              <span>
                Next run:{" "}
                <span className="font-medium text-white">
                  {formatRunTime(status?.next_discovery_at)}
                </span>
              </span>
            </div>
            <div className="flex items-center gap-1.5">
              <RefreshCw className="h-3.5 w-3.5 text-white/40" />
              <span>
                Run frequency: <span className="font-medium text-white">Every 60 minutes</span>
              </span>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            {isActive ? (
              <button
                type="button"
                onClick={() => run("pause")}
                disabled={!!busy}
                className="inline-flex h-10 items-center gap-2 rounded-lg border border-white/20 bg-white/[0.06] px-4 text-[13px] font-semibold text-white transition hover:bg-white/[0.12] disabled:opacity-60"
              >
                <Pause className="h-4 w-4" />
                {busy === "pause" ? "Pausing…" : "Pause"}
              </button>
            ) : (
              <button
                type="button"
                onClick={() => run(isPaused ? "resume" : "start")}
                disabled={!!busy}
                className="inline-flex h-10 items-center gap-2 rounded-lg border border-white/20 bg-white/[0.06] px-4 text-[13px] font-semibold text-white transition hover:bg-white/[0.12] disabled:opacity-60"
              >
                <Play className="h-4 w-4" />
                {busy === "start" || busy === "resume"
                  ? "Starting…"
                  : isPaused
                    ? "Resume"
                    : "Start"}
              </button>
            )}
            <button
              type="button"
              onClick={() => run("stop")}
              disabled={!!busy || status?.status === "stopped"}
              className="inline-flex h-10 items-center gap-2 rounded-lg bg-rose-600 px-4 text-[13px] font-semibold text-white transition hover:bg-rose-700 disabled:opacity-50"
            >
              <Square className="h-3.5 w-3.5 fill-current" />
              {busy === "stop" ? "Stopping…" : "Stop"}
            </button>
          </div>
        </div>
      </div>

      {/* Metrics */}
      <div className="mb-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[
          {
            label: "Last discovery",
            value: formatRunTime(status?.last_discovery_at),
            hint:
              status?.jobs_processed_today != null
                ? `${status.jobs_processed_today} jobs scanned today`
                : undefined,
          },
          {
            label: "Next discovery",
            value: formatRunTime(status?.next_discovery_at),
            hint: minutesUntil(status?.next_discovery_at) || undefined,
          },
          {
            label: "Jobs today",
            value: String(status?.jobs_processed_today ?? 0),
          },
          {
            label: "Submitted total",
            value: String(status?.applications_submitted_total ?? 0),
          },
        ].map((m) => (
          <div
            key={m.label}
            className="rounded-2xl bg-white p-4 border border-line shadow-tile"
          >
            <p className="text-[11px] font-medium text-ink-muted">{m.label}</p>
            <p className="mt-1.5 text-[1.35rem] font-semibold tracking-tight text-slate-900 tabular-nums">
              {m.value}
            </p>
            {m.hint && <p className="mt-1 text-[12px] text-ink-muted">{m.hint}</p>}
          </div>
        ))}
      </div>

      {/* Settings + Activity */}
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-2xl bg-white p-5 border border-line shadow-tile">
          <div className="mb-5 flex items-center justify-between gap-3">
            <h2 className="text-[15px] font-semibold text-slate-900">Operating Settings</h2>
            {saved && (
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700">
                <Check className="h-3 w-3" strokeWidth={3} />
                Saved
              </span>
            )}
          </div>

          <div className="space-y-4">
            <div>
              <label className="mb-1.5 block text-[12px] font-medium text-ink-secondary">
                Automation mode
              </label>
              <div className="relative">
                <select
                  value={mode}
                  onChange={(e) => {
                    setMode(e.target.value);
                    setSaved(false);
                  }}
                  className="h-10 w-full appearance-none rounded-xl bg-[#f4f6f8] px-3 pr-9 text-sm font-medium text-slate-900 ring-1 ring-inset ring-line focus:outline-none focus:ring-2 focus:ring-brand-600/30"
                >
                  <option value="approval">
                    Approval — prepare applications and wait for your review
                  </option>
                  <option value="hybrid">
                    Hybrid — auto standard forms, review sensitive questions
                  </option>
                  <option value="full_autopilot">
                    Full Autopilot — submit when authorised
                  </option>
                </select>
                <ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-muted" />
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1.5 block text-[12px] font-medium text-ink-secondary">
                  Max daily applications
                </label>
                <input
                  type="number"
                  min={1}
                  max={100}
                  value={maxDaily}
                  onChange={(e) => {
                    setMaxDaily(Number(e.target.value));
                    setSaved(false);
                  }}
                  className="h-10 w-full rounded-xl bg-[#f4f6f8] px-3 text-sm font-medium text-slate-900 tabular-nums ring-1 ring-inset ring-line focus:outline-none focus:ring-2 focus:ring-brand-600/30"
                />
              </div>
              <div>
                <label className="mb-1.5 block text-[12px] font-medium text-ink-secondary">
                  Minimum match score
                </label>
                <input
                  type="number"
                  min={0}
                  max={1}
                  step={0.05}
                  value={minScore}
                  onChange={(e) => {
                    setMinScore(Number(e.target.value));
                    setSaved(false);
                  }}
                  className="h-10 w-full rounded-xl bg-[#f4f6f8] px-3 text-sm font-medium text-slate-900 tabular-nums ring-1 ring-inset ring-line focus:outline-none focus:ring-2 focus:ring-brand-600/30"
                />
              </div>
            </div>

            <button
              type="button"
              onClick={() => setAdvancedOpen((v) => !v)}
              className="flex w-full items-center justify-between rounded-xl px-1 py-2 text-left text-sm font-medium text-slate-900 hover:bg-[#f4f6f8]"
            >
              Advanced preferences
              <ChevronDown
                className={cn(
                  "h-4 w-4 text-ink-muted transition",
                  advancedOpen && "rotate-180"
                )}
              />
            </button>
            {advancedOpen && (
              <div className="rounded-xl bg-[#f8f9fb] px-4 py-3 text-[13px] text-ink-secondary">
                Auto-submit is{" "}
                {mode === "hybrid" || mode === "full_autopilot" ? "enabled" : "disabled"}{" "}
                for the selected automation mode. Visa, EEO, and other sensitive employer
                questions always require your review before submit.
              </div>
            )}

            <button
              type="button"
              onClick={saveSettings}
              disabled={busy === "settings"}
              className="inline-flex h-10 items-center justify-center rounded-lg bg-brand-600 px-4 text-[13px] font-semibold text-white transition hover:bg-brand-700 disabled:opacity-60"
            >
              {busy === "settings" ? "Saving…" : "Save settings"}
            </button>
          </div>
        </div>

        <div className="rounded-2xl bg-white p-5 border border-line shadow-tile">
          <div className="mb-5 flex items-center justify-between gap-3">
            <h2 className="text-[15px] font-semibold text-slate-900">Agent Activity</h2>
            <Link
              href="/applications"
              className="text-xs font-semibold text-brand-600 hover:text-brand-700"
            >
              View full activity
            </Link>
          </div>

          {activity.length === 0 ? (
            <div className="flex h-56 items-center justify-center rounded-xl bg-[#f8f9fb] text-sm text-ink-secondary">
              No agent activity yet. Start Autopilot to begin.
            </div>
          ) : (
            <ol>
              {activity.map((task, idx) => {
                const done =
                  task.status === "completed" ||
                  task.status === "success" ||
                  task.status === "SUCCEEDED";
                const active =
                  task.status === "running" ||
                  task.status === "in_progress" ||
                  task.status === "pending";
                const last = idx === activity.length - 1;
                const when =
                  formatTimeOnly(task.completed_at || task.started_at) ||
                  (active ? "In progress" : "");
                return (
                  <li key={task.id} className="relative flex gap-3.5 pb-6 last:pb-0">
                    {!last && (
                      <span className="absolute left-[11px] top-6 h-[calc(100%-14px)] w-px bg-line" />
                    )}
                    <span
                      className={cn(
                        "relative z-[1] flex h-6 w-6 shrink-0 items-center justify-center rounded-full",
                        done
                          ? "bg-emerald-600 text-white"
                          : active
                            ? "border-2 border-brand-500 bg-white"
                            : "border-2 border-line bg-white"
                      )}
                    >
                      {done && <Check className="h-3.5 w-3.5" strokeWidth={3} />}
                    </span>
                    <div className="min-w-0 pt-0.5">
                      <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                        <p className="text-sm font-medium text-slate-900">{taskTitle(task)}</p>
                        {when && (
                          <span className="text-[12px] text-ink-muted">{when}</span>
                        )}
                      </div>
                      <p className="mt-0.5 text-[13px] text-ink-secondary">{taskDetail(task)}</p>
                    </div>
                  </li>
                );
              })}
            </ol>
          )}
        </div>
      </div>
    </AppShell>
  );
}
