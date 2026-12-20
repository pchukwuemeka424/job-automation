"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowDown,
  ArrowRight,
  ArrowUp,
  Calendar,
  Check,
  ChevronDown,
  Clock3,
  FileText,
  Inbox,
  Link2,
  Loader2,
  Mail,
  Pause,
  Play,
  RefreshCw,
  Search,
  Send,
  SlidersHorizontal,
  Target,
  Upload,
  Zap,
} from "lucide-react";
import { AppShell, HeaderActions } from "@/components/AppShell";
import { ErrorBanner } from "@/components/ui";
import { activityApi, autopilotApi } from "@/lib/api";
import { useLiveRefresh } from "@/lib/useLiveRefresh";
import { firstName, useWorkspace } from "@/lib/useWorkspace";
import { cn } from "@/lib/utils";

type TrendKey = "discovered" | "matched" | "prepared" | "submitted" | "awaiting" | "responses";
type TrendTotals = Record<TrendKey, number>;
type TrendDay = TrendTotals & { date: string };

type Analytics = {
  autopilot_status: string;
  jobs_discovered: number;
  suitable_matches: number;
  applications_prepared: number;
  applications_submitted: number;
  applications_awaiting_review: number;
  employer_responses: number;
  daily?: TrendDay[];
  last_7_days?: TrendTotals;
  previous_7_days?: TrendTotals;
};

type AutopilotStatus = {
  status: string;
  last_discovery_at?: string;
  next_discovery_at?: string;
  emergency_stop: boolean;
};

type Notification = {
  id: string;
  type?: string;
  title?: string;
  message?: string;
  created_at?: string;
};

const CARD = "rounded-2xl border border-line bg-white shadow-tile";

function greeting() {
  const h = new Date().getHours();
  if (h < 12) return "Good morning";
  if (h < 18) return "Good afternoon";
  return "Good evening";
}

function isSameDay(a: Date, b: Date) {
  return (
    a.getFullYear() === b.getFullYear() &&
    a.getMonth() === b.getMonth() &&
    a.getDate() === b.getDate()
  );
}

function formatRunTime(value?: string | null) {
  if (!value) return "—";
  const d = new Date(value);
  const now = new Date();
  const time = d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
  if (isSameDay(d, now)) return `Today, ${time}`;
  const tomorrow = new Date(now);
  tomorrow.setDate(now.getDate() + 1);
  if (isSameDay(d, tomorrow)) return `Tomorrow, ${time}`;
  return `${d.toLocaleDateString(undefined, { month: "short", day: "numeric" })}, ${time}`;
}

function formatActivityTime(value?: string) {
  if (!value) return "";
  const d = new Date(value);
  if (isSameDay(d, new Date())) {
    return d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
  }
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function percentChange(current: number, previous: number) {
  if (current === previous) return 0;
  if (previous === 0) return 100;
  return Math.round(((current - previous) / previous) * 100);
}

function DeltaPill({ current, previous }: { current: number; previous: number }) {
  const change = percentChange(current, previous);
  if (change === 0) {
    return (
      <span className="inline-flex items-center rounded-full bg-slate-100 px-2 py-0.5 text-[10.5px] font-semibold text-slate-500">
        — No change
      </span>
    );
  }
  const up = change > 0;
  const Icon = up ? ArrowUp : ArrowDown;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-0.5 rounded-full px-2 py-0.5 text-[10.5px] font-semibold",
        up ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-600"
      )}
    >
      <Icon className="h-3 w-3" strokeWidth={2.5} />
      {Math.abs(change)}%
    </span>
  );
}

function niceScale(max: number) {
  if (max <= 4) return { top: 4, step: 1 };
  const rough = max / 4;
  const magnitude = Math.pow(10, Math.floor(Math.log10(rough)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * magnitude).find((s) => s >= rough) ?? rough;
  return { top: Math.ceil(max / step) * step, step };
}

const SERIES = [
  { key: "discovered", label: "Discovered", color: "#7ea2f3", width: 2 },
  { key: "matched", label: "Matched", color: "#2557e6", width: 2 },
  { key: "submitted", label: "Submitted", color: "#0f172a", width: 2 },
] as const;

function PerformanceChart({ days }: { days: TrendDay[] }) {
  const W = 600;
  const H = 170;
  const max = Math.max(1, ...days.flatMap((d) => SERIES.map((s) => d[s.key])));
  const { top, step } = niceScale(max);
  const ticks = Array.from({ length: Math.round(top / step) + 1 }, (_, i) => top - i * step);
  const x = (i: number) => (days.length <= 1 ? W / 2 : (i / (days.length - 1)) * W);
  const y = (v: number) => H - (v / top) * H;
  const path = (key: TrendKey) =>
    days.map((d, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(d[key]).toFixed(1)}`).join(" ");
  const area = `${path("discovered")} L${x(days.length - 1)},${H} L${x(0)},${H} Z`;
  const labelEvery = days.length > 7 ? 2 : 1;

  return (
    <div className="flex gap-3">
      <div className="relative h-[170px] w-6 shrink-0 text-right text-[10.5px] leading-none text-slate-400">
        {ticks.map((t) => (
          <span
            key={t}
            className="absolute right-0 -translate-y-1/2"
            style={{ top: `${(y(t) / H) * 100}%` }}
          >
            {Number.isInteger(t) ? t : t.toFixed(1)}
          </span>
        ))}
      </div>
      <div className="min-w-0 flex-1">
        <div className="relative h-[170px]">
          <svg
            viewBox={`0 0 ${W} ${H}`}
            preserveAspectRatio="none"
            className="absolute inset-0 h-full w-full overflow-visible"
          >
            <defs>
              <linearGradient id="discoveredFill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#7ea2f3" stopOpacity="0.28" />
                <stop offset="100%" stopColor="#7ea2f3" stopOpacity="0.04" />
              </linearGradient>
            </defs>
            {ticks.map((t) => (
              <line
                key={t}
                x1={0}
                x2={W}
                y1={y(t)}
                y2={y(t)}
                stroke="#eef0f4"
                vectorEffect="non-scaling-stroke"
              />
            ))}
            <path d={area} fill="url(#discoveredFill)" />
            {SERIES.map((s) => (
              <path
                key={s.key}
                d={path(s.key)}
                fill="none"
                stroke={s.color}
                strokeWidth={s.width}
                strokeLinejoin="round"
                strokeLinecap="round"
                vectorEffect="non-scaling-stroke"
              />
            ))}
          </svg>
          {SERIES.map((s) => {
            const last = days[days.length - 1];
            if (!last) return null;
            return (
              <span
                key={s.key}
                className="absolute h-2 w-2 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-white"
                style={{
                  left: `${(x(days.length - 1) / W) * 100}%`,
                  top: `${(y(last[s.key]) / H) * 100}%`,
                  background: s.color,
                }}
              />
            );
          })}
        </div>
        <div className="relative mt-3 h-4 text-[10.5px] text-slate-400">
          {days.map((d, i) =>
            i % labelEvery === 0 ? (
              <span
                key={d.date}
                className="absolute -translate-x-1/2 whitespace-nowrap"
                style={{ left: `${(x(i) / W) * 100}%` }}
              >
                {new Date(`${d.date}T00:00:00`).toLocaleDateString(undefined, {
                  month: "short",
                  day: "numeric",
                })}
              </span>
            ) : null
          )}
        </div>
      </div>
    </div>
  );
}

function activityPresentation(n: Notification) {
  const type = (n.type || "").toLowerCase();
  const text = `${n.title || ""} ${n.message || ""}`;
  if (type.includes("submit")) {
    return {
      icon: Send,
      iconClass: "bg-brand-50 text-brand-600",
      badge: "Submitted",
      badgeClass: "bg-emerald-50 text-emerald-700",
    };
  }
  if (type.includes("prepar") || type.includes("ready") || type.includes("review")) {
    return {
      icon: FileText,
      iconClass: "bg-brand-50 text-brand-600",
      badge: "Prepared",
      badgeClass: "bg-brand-50 text-brand-700",
    };
  }
  if (type.includes("match")) {
    const pct = text.match(/(\d{1,3})\s?%/);
    return {
      icon: Target,
      iconClass: "bg-emerald-50 text-emerald-600",
      badge: pct ? `${pct[1]}% match` : "New match",
      badgeClass: "bg-amber-50 text-amber-700",
    };
  }
  if (type.includes("response") || type.includes("email") || type.includes("employer")) {
    return {
      icon: Mail,
      iconClass: "bg-violet-50 text-violet-600",
      badge: "Response",
      badgeClass: "bg-violet-50 text-violet-700",
    };
  }
  if (type.includes("discover") || type.includes("job")) {
    const count = text.match(/(\d+)\s+(?:new\s+)?(?:jobs|vacancies|roles)/i);
    return {
      icon: Search,
      iconClass: "bg-brand-50 text-brand-600",
      badge: count ? `${count[1]} jobs` : "Discovered",
      badgeClass: "bg-slate-100 text-slate-600",
    };
  }
  return {
    icon: Clock3,
    iconClass: "bg-slate-100 text-slate-500",
    badge: "Update",
    badgeClass: "bg-slate-100 text-slate-600",
  };
}

const QUICK_ACTIONS = [
  { href: "/cv", title: "Upload / update CV", desc: "Keep your profile current", icon: Upload },
  {
    href: "/preferences",
    title: "Job preferences",
    desc: "Set titles, salary and location",
    icon: SlidersHorizontal,
  },
  { href: "/review", title: "Review queue", desc: "Approve pending applications", icon: Inbox },
  { href: "/integrations", title: "Integrations", desc: "Gmail, Telegram and Adzuna", icon: Link2 },
];

export default function OverviewPage() {
  const workspace = useWorkspace();
  const [analytics, setAnalytics] = useState<Analytics | null>(null);
  const [autopilot, setAutopilot] = useState<AutopilotStatus | null>(null);
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [hello, setHello] = useState("Hello");
  const [range, setRange] = useState<7 | 14>(14);

  async function load() {
    const [a, act, ap] = await Promise.all([
      activityApi.analytics(),
      activityApi.activity(),
      autopilotApi.status(),
    ]);
    setAnalytics(a as Analytics);
    setNotifications(((act as { notifications?: Notification[] }).notifications || []).slice(0, 4));
    setAutopilot(ap as AutopilotStatus);
  }

  useEffect(() => {
    setHello(greeting());
    load().catch((e) => setError(e.message));
  }, []);

  useLiveRefresh(() => load(), { intervalMs: 5000 });

  const isActive = autopilot?.status === "running";
  const isPaused = autopilot?.status === "paused";

  async function toggleAutopilot() {
    setBusy(true);
    setError("");
    try {
      if (isActive) {
        setAutopilot((await autopilotApi.pause()) as AutopilotStatus);
      } else if (isPaused) {
        setAutopilot((await autopilotApi.resume()) as AutopilotStatus);
      } else {
        setAutopilot((await autopilotApi.start()) as AutopilotStatus);
      }
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Autopilot action failed");
    } finally {
      setBusy(false);
    }
  }

  const days = useMemo(() => (analytics?.daily || []).slice(-range), [analytics, range]);
  const today = days[days.length - 1];
  const last7 = analytics?.last_7_days;
  const prev7 = analytics?.previous_7_days;

  const metrics: Array<{
    key: TrendKey;
    label: string;
    value: number;
    icon: typeof Search;
    iconClass: string;
  }> = [
    {
      key: "discovered",
      label: "Jobs discovered",
      value: last7?.discovered ?? analytics?.jobs_discovered ?? 0,
      icon: Search,
      iconClass: "bg-brand-50 text-brand-600",
    },
    {
      key: "matched",
      label: "Suitable matches",
      value: last7?.matched ?? analytics?.suitable_matches ?? 0,
      icon: Target,
      iconClass: "bg-brand-50 text-brand-600",
    },
    {
      key: "prepared",
      label: "Prepared",
      value: last7?.prepared ?? analytics?.applications_prepared ?? 0,
      icon: FileText,
      iconClass: "bg-brand-50 text-brand-600",
    },
    {
      key: "submitted",
      label: "Submitted",
      value: last7?.submitted ?? analytics?.applications_submitted ?? 0,
      icon: Send,
      iconClass: "bg-brand-50 text-brand-600",
    },
    {
      key: "awaiting",
      label: "Awaiting review",
      value: analytics?.applications_awaiting_review ?? 0,
      icon: Clock3,
      iconClass: "bg-amber-50 text-amber-600",
    },
    {
      key: "responses",
      label: "Responses",
      value: last7?.responses ?? analytics?.employer_responses ?? 0,
      icon: Mail,
      iconClass: "bg-brand-50 text-brand-600",
    },
  ];

  const pipelineSteps = [
    {
      label: "Job discovery",
      detail: "Searching Adzuna for UK vacancies",
      done: (analytics?.jobs_discovered ?? 0) > 0,
    },
    {
      label: "Job matching",
      detail: "Evaluating new opportunities",
      done: (analytics?.suitable_matches ?? 0) > 0,
    },
    {
      label: "Application preparation",
      detail: "Generating tailored CVs and cover letters",
      done: (analytics?.applications_prepared ?? 0) > 0,
    },
    {
      label: "Application submission",
      detail: isActive ? "Submitting authorised applications…" : "Submitting authorised applications",
      done: (analytics?.applications_submitted ?? 0) > 0,
    },
  ];
  const currentStep = isActive ? pipelineSteps.findIndex((s) => !s.done) : -1;
  const runningStep = isActive && currentStep === -1 ? pipelineSteps.length - 1 : currentStep;

  const name = firstName(workspace?.name || "");

  return (
    <AppShell hideTopChrome>
      {/* Header */}
      <div className="mb-6 flex items-start justify-between gap-4 pt-6">
        <div>
          <h1 className="text-[28px] font-semibold leading-tight tracking-[-0.02em] text-slate-900">
            {hello}
            {name ? `, ${name}` : ""}
          </h1>
          <p className="mt-1 text-[14px] text-slate-500">
            Your AI job application agent is {isActive ? "ready and working" : "standing by"} for
            you.
          </p>
        </div>
        <HeaderActions />
      </div>

      <ErrorBanner message={error} />

      {/* Autopilot banner */}
      <div className="mb-7 rounded-2xl bg-midnight px-5 py-5 text-white md:px-6">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex min-w-0 items-center gap-4">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl border border-white/15 bg-white/[0.04]">
              <Zap className="h-5 w-5 text-white" strokeWidth={1.8} />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span
                  className={cn(
                    "h-2 w-2 rounded-full",
                    isActive ? "bg-emerald-400 shadow-[0_0_0_3px_rgba(52,211,153,0.2)]" : "bg-amber-300"
                  )}
                />
                <p className="text-[16px] font-semibold tracking-tight">
                  {isActive ? "Autopilot is active" : isPaused ? "Autopilot is paused" : "Autopilot is off"}
                </p>
              </div>
              <p className="mt-1 max-w-md text-[13px] leading-snug text-white/65">
                {isActive
                  ? "Discovering jobs, matching opportunities and submitting applications automatically."
                  : "Start Autopilot to discover jobs and prepare applications in the background."}
              </p>
            </div>
          </div>

          <div className="flex shrink-0 flex-wrap items-center gap-x-7 gap-y-3 lg:flex-nowrap">
            <div className="flex items-center gap-2.5">
              <Calendar className="h-4 w-4 text-white/55" strokeWidth={1.8} />
              <div>
                <p className="text-[11px] text-white/55">Last run</p>
                <p className="text-[13px] font-semibold">
                  {formatRunTime(autopilot?.last_discovery_at)}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2.5">
              <RefreshCw className="h-4 w-4 text-white/55" strokeWidth={1.8} />
              <div>
                <p className="text-[11px] text-white/55">Next run</p>
                <p className="text-[13px] font-semibold">
                  {isActive ? formatRunTime(autopilot?.next_discovery_at) : "—"}
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={toggleAutopilot}
              disabled={busy}
              className="inline-flex h-10 items-center gap-2 rounded-lg border border-white/20 bg-white/[0.06] px-4 text-[13px] font-semibold text-white transition hover:bg-white/[0.12] disabled:opacity-60"
            >
              {busy ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : isActive ? (
                <Pause className="h-3.5 w-3.5 fill-current" />
              ) : (
                <Play className="h-3.5 w-3.5 fill-current" />
              )}
              {isActive ? "Pause autopilot" : isPaused ? "Resume autopilot" : "Start autopilot"}
            </button>
          </div>
        </div>
      </div>

      {/* Last 7 days */}
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-[15px] font-semibold text-slate-900">Last 7 days</h2>
        {last7 && prev7 && (
          <p className="text-[12px] text-slate-500">Change shown against the previous 7 days</p>
        )}
      </div>
      <div className="mb-5 grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
        {metrics.map((m) => {
          const Icon = m.icon;
          return (
            <div key={m.key} className={cn(CARD, "p-4")}>
              <div className="flex items-center gap-2.5">
                <span
                  className={cn(
                    "flex h-8 w-8 shrink-0 items-center justify-center rounded-lg",
                    m.iconClass
                  )}
                >
                  <Icon className="h-4 w-4" strokeWidth={1.8} />
                </span>
                <p className="text-[12px] leading-tight text-slate-600">{m.label}</p>
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-x-2 gap-y-1">
                <p className="text-[26px] font-semibold leading-none tracking-tight text-slate-900 tabular-nums">
                  {m.value}
                </p>
                {last7 && prev7 && (
                  <DeltaPill current={last7[m.key]} previous={prev7[m.key]} />
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* Chart + pipeline */}
      <div className="mb-5 grid gap-5 lg:grid-cols-[1.65fr_1fr]">
        <div className={cn(CARD, "p-5")}>
          <div className="mb-4 flex items-start justify-between gap-3">
            <div>
              <h2 className="text-[15px] font-semibold text-slate-900">Application performance</h2>
              <p className="mt-0.5 text-[12px] text-slate-500">
                Your job search activity over the last {range} days.
              </p>
            </div>
            <label className="relative inline-flex items-center">
              <Calendar className="pointer-events-none absolute left-3 h-3.5 w-3.5 text-slate-500" />
              <select
                value={range}
                onChange={(e) => setRange(Number(e.target.value) as 7 | 14)}
                className="h-9 appearance-none rounded-lg border border-line bg-white pl-8 pr-8 text-[12px] font-medium text-slate-700 focus:outline-none focus:ring-2 focus:ring-brand-500/30"
              >
                <option value={14}>Last 14 days</option>
                <option value={7}>Last 7 days</option>
              </select>
              <ChevronDown className="pointer-events-none absolute right-2.5 h-3.5 w-3.5 text-slate-500" />
            </label>
          </div>

          <div className="mb-4 flex flex-wrap items-center gap-x-5 gap-y-2 text-[12px] text-slate-500">
            {SERIES.map((s) => (
              <span key={s.key} className="inline-flex items-center gap-1.5">
                <span className="h-0.5 w-3.5 rounded-full" style={{ background: s.color }} />
                {s.label}
                <span className="font-semibold text-slate-900 tabular-nums">{today?.[s.key] ?? 0}</span>
                today
              </span>
            ))}
          </div>

          {days.length ? (
            <PerformanceChart days={days} />
          ) : (
            <div className="flex h-[190px] items-center justify-center rounded-xl bg-slate-50 text-[13px] text-slate-500">
              No performance data yet. Start Autopilot to begin discovering jobs.
            </div>
          )}
        </div>

        <div className={cn(CARD, "p-5")}>
          <div className="mb-5 flex items-center justify-between gap-3">
            <h2 className="text-[15px] font-semibold text-slate-900">Autopilot pipeline</h2>
            <span
              className={cn(
                "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold",
                isActive ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-600"
              )}
            >
              <span
                className={cn(
                  "h-1.5 w-1.5 rounded-full",
                  isActive ? "bg-emerald-500" : "bg-slate-400"
                )}
              />
              {isActive ? "Active" : isPaused ? "Paused" : "Off"}
            </span>
          </div>
          <ol>
            {pipelineSteps.map((step, idx) => {
              const last = idx === pipelineSteps.length - 1;
              const running = idx === runningStep;
              return (
                <li key={step.label} className="relative flex gap-3 pb-5 last:pb-0">
                  {!last && (
                    <span className="absolute left-[10px] top-[24px] h-[calc(100%-26px)] w-px bg-slate-200" />
                  )}
                  <span className="relative z-[1] flex h-[21px] w-[21px] shrink-0 items-center justify-center">
                    {running ? (
                      <Loader2 className="h-[21px] w-[21px] animate-spin text-brand-600" strokeWidth={2} />
                    ) : step.done ? (
                      <span className="flex h-[21px] w-[21px] items-center justify-center rounded-full bg-emerald-600 text-white">
                        <Check className="h-3 w-3" strokeWidth={3} />
                      </span>
                    ) : (
                      <span className="h-[21px] w-[21px] rounded-full border-2 border-slate-200 bg-white" />
                    )}
                  </span>
                  <div className="min-w-0">
                    <p
                      className={cn(
                        "text-[13px] font-semibold leading-[21px]",
                        step.done || running ? "text-slate-900" : "text-slate-500"
                      )}
                    >
                      {step.label}
                    </p>
                    <p className="text-[12px] text-slate-500">{step.detail}</p>
                  </div>
                </li>
              );
            })}
          </ol>
        </div>
      </div>

      {/* Activity + quick actions */}
      <div className="grid gap-5 lg:grid-cols-[1.65fr_1fr]">
        <div className={cn(CARD, "p-5")}>
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-[15px] font-semibold text-slate-900">Recent activity</h2>
            <Link
              href="/applications"
              className="inline-flex items-center gap-1 text-[12px] font-semibold text-brand-600 hover:text-brand-700"
            >
              View all activity
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          {notifications.length ? (
            <ul className="divide-y divide-line border-t border-line">
              {notifications.map((n) => {
                const p = activityPresentation(n);
                const Icon = p.icon;
                return (
                  <li key={n.id} className="flex items-center gap-3 py-3.5">
                    <span
                      className={cn(
                        "flex h-9 w-9 shrink-0 items-center justify-center rounded-lg",
                        p.iconClass
                      )}
                    >
                      <Icon className="h-4 w-4" strokeWidth={1.8} />
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-[13px] font-semibold text-slate-900">{n.title}</p>
                      <p className="truncate text-[12px] text-slate-500">{n.message}</p>
                    </div>
                    <span className="hidden whitespace-nowrap text-[12px] text-slate-500 sm:block">
                      {formatActivityTime(n.created_at)}
                    </span>
                    <span
                      className={cn(
                        "inline-flex min-w-[76px] justify-center whitespace-nowrap rounded-full px-2.5 py-1 text-[11px] font-semibold",
                        p.badgeClass
                      )}
                    >
                      {p.badge}
                    </span>
                  </li>
                );
              })}
            </ul>
          ) : (
            <div className="flex h-48 items-center justify-center rounded-xl border-t border-line text-[13px] text-slate-500">
              No activity yet. Upload your CV and start Autopilot.
            </div>
          )}
        </div>

        <div className={cn(CARD, "p-5")}>
          <h2 className="mb-4 text-[15px] font-semibold text-slate-900">Quick actions</h2>
          <div className="space-y-3">
            {QUICK_ACTIONS.map((item) => {
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className="group block rounded-xl border border-line p-3.5 transition hover:border-brand-200 hover:bg-brand-50/40"
                >
                  <div className="mb-3 flex items-start justify-between">
                    <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
                      <Icon className="h-4 w-4" strokeWidth={1.8} />
                    </span>
                    <ArrowRight className="h-4 w-4 text-slate-500 transition group-hover:translate-x-0.5 group-hover:text-brand-600" />
                  </div>
                  <p className="text-[13px] font-semibold text-slate-900">{item.title}</p>
                  <p className="mt-0.5 text-[12px] text-slate-500">{item.desc}</p>
                </Link>
              );
            })}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
