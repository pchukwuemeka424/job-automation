import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatDate(value?: string | null) {
  if (!value) return "—";
  return new Date(value).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatStatusLabel(status: string) {
  return status.replace(/_/g, " ").toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase());
}

export function statusColor(status: string) {
  const map: Record<string, string> = {
    SUBMITTED: "bg-emerald-50 text-emerald-700 ring-emerald-200/80",
    READY_FOR_REVIEW: "bg-amber-50 text-amber-800 ring-amber-200/80",
    AWAITING_HUMAN_INTERVENTION: "bg-orange-50 text-orange-800 ring-orange-200/80",
    AWAITING_CREDENTIALS: "bg-orange-50 text-orange-800 ring-orange-200/80",
    SUBMISSION_FAILED: "bg-red-50 text-red-700 ring-red-200/80",
    MATCHED: "bg-sky-50 text-sky-800 ring-sky-200/80",
    EMPLOYER_RESPONSE_RECEIVED: "bg-navy-50 text-navy-700 ring-navy-200/80",
    REJECTED: "bg-slate-100 text-slate-600 ring-slate-200/80",
    PREPARING: "bg-sky-50 text-sky-800 ring-sky-200/80",
    SUBMITTING: "bg-sky-50 text-sky-800 ring-sky-200/80",
    CONFIRMATION_PENDING: "bg-amber-50 text-amber-800 ring-amber-200/80",
    running: "bg-emerald-50 text-emerald-700 ring-emerald-200/80",
    paused: "bg-amber-50 text-amber-800 ring-amber-200/80",
    stopped: "bg-slate-100 text-slate-600 ring-slate-200/80",
    APPLY: "bg-emerald-50 text-emerald-700 ring-emerald-200/80",
    REVIEW: "bg-amber-50 text-amber-800 ring-amber-200/80",
    completed: "bg-emerald-50 text-emerald-700 ring-emerald-200/80",
    failed: "bg-red-50 text-red-700 ring-red-200/80",
    pending: "bg-slate-100 text-slate-600 ring-slate-200/80",
  };
  return map[status] || "bg-slate-50 text-slate-700 ring-slate-200/80";
}
