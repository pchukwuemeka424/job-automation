"use client";

import Link from "next/link";
import { Bell } from "lucide-react";
import { initials, useWorkspace } from "@/lib/useWorkspace";
import { Sidebar } from "./Sidebar";

export function HeaderActions() {
  const workspace = useWorkspace();
  return (
    <div className="flex items-center gap-3">
      <Link
        href="/responses"
        className="relative flex h-10 w-10 items-center justify-center rounded-xl border border-line bg-white text-slate-600 shadow-tile transition hover:text-slate-900"
        aria-label="Notifications"
      >
        <Bell className="h-[17px] w-[17px]" strokeWidth={1.8} />
        <span className="absolute right-2.5 top-2.5 h-2 w-2 rounded-full border-2 border-white bg-brand-600" />
      </Link>
      <Link
        href="/settings"
        className="flex h-10 w-10 items-center justify-center rounded-full bg-midnight text-[12px] font-semibold text-white"
        aria-label="Account"
      >
        {initials(workspace?.name || "", workspace?.email)}
      </Link>
    </div>
  );
}

export function AppShell({
  children,
  hideTopChrome = false,
}: {
  children: React.ReactNode;
  hideTopChrome?: boolean;
}) {
  return (
    <div className="flex min-h-screen bg-[#f6f7fa]">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        {!hideTopChrome && (
          <header className="flex items-center justify-end px-6 pt-5 lg:px-8">
            <HeaderActions />
          </header>
        )}
        <main className="flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-[1200px] px-6 pb-12 pt-3 lg:px-8">{children}</div>
        </main>
      </div>
    </div>
  );
}
