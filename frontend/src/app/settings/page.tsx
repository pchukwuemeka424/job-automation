"use client";

import Link from "next/link";
import { ArrowRight, Link2, SlidersHorizontal, Zap } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Card, PageHeader } from "@/components/ui";
import { initials, useWorkspace } from "@/lib/useWorkspace";

const SHORTCUTS = [
  {
    href: "/autopilot",
    title: "Autopilot settings",
    desc: "Automation mode, daily limits and match threshold",
    icon: Zap,
  },
  {
    href: "/preferences",
    title: "Job preferences",
    desc: "Target titles, locations, salary and filters",
    icon: SlidersHorizontal,
  },
  {
    href: "/integrations",
    title: "Integrations",
    desc: "Gmail, Telegram and job board credentials",
    icon: Link2,
  },
];

export default function SettingsPage() {
  const workspace = useWorkspace();

  return (
    <AppShell>
      <PageHeader title="Settings" description="Manage your account and workspace configuration." />

      <div className="grid gap-5 lg:grid-cols-[1fr_1.4fr]">
        <Card padding="lg">
          <h2 className="mb-4 text-[15px] font-semibold text-slate-900">Account</h2>
          <div className="flex items-center gap-3">
            <span className="flex h-12 w-12 items-center justify-center rounded-full bg-midnight text-[14px] font-semibold text-white">
              {initials(workspace?.name || "", workspace?.email)}
            </span>
            <div className="min-w-0">
              <p className="truncate text-[14px] font-semibold text-slate-900">
                {workspace?.name || "—"}
              </p>
              <p className="truncate text-[13px] text-slate-500">{workspace?.email || "—"}</p>
            </div>
          </div>
          <dl className="mt-5 divide-y divide-line border-t border-line text-[13px]">
            <div className="flex justify-between py-3">
              <dt className="text-slate-500">Full name</dt>
              <dd className="font-medium text-slate-900">{workspace?.name || "—"}</dd>
            </div>
            <div className="flex justify-between py-3">
              <dt className="text-slate-500">Email</dt>
              <dd className="font-medium text-slate-900">{workspace?.email || "—"}</dd>
            </div>
          </dl>
          <p className="mt-2 text-[12px] text-slate-500">
            Contact details used in applications are managed on{" "}
            <Link href="/cv" className="font-semibold text-brand-600 hover:text-brand-700">
              My CV
            </Link>
            .
          </p>
        </Card>

        <Card padding="lg">
          <h2 className="mb-4 text-[15px] font-semibold text-slate-900">Workspace</h2>
          <div className="space-y-3">
            {SHORTCUTS.map((s) => {
              const Icon = s.icon;
              return (
                <Link
                  key={s.href}
                  href={s.href}
                  className="group flex items-center gap-3 rounded-xl border border-line p-3.5 transition hover:border-brand-200 hover:bg-brand-50/40"
                >
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
                    <Icon className="h-4 w-4" strokeWidth={1.8} />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block text-[13px] font-semibold text-slate-900">{s.title}</span>
                    <span className="block text-[12px] text-slate-500">{s.desc}</span>
                  </span>
                  <ArrowRight className="h-4 w-4 text-slate-500 transition group-hover:translate-x-0.5 group-hover:text-brand-600" />
                </Link>
              );
            })}
          </div>
        </Card>
      </div>
    </AppShell>
  );
}
