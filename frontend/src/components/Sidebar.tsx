"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  ChevronDown,
  FileText,
  Home,
  Inbox,
  Layers,
  Link2,
  Mail,
  Search,
  Settings,
  SlidersHorizontal,
  Target,
  Workflow,
  Zap,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { initials, shortName, useWorkspace } from "@/lib/useWorkspace";

type NavItem = {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
  badge?: "review";
};

const NAV_WORKSPACE: NavItem[] = [
  { href: "/overview", label: "Overview", icon: Home },
  { href: "/autopilot", label: "Autopilot", icon: Zap },
  { href: "/pipeline", label: "Pipeline", icon: Workflow },
  { href: "/discover", label: "Discover jobs", icon: Search },
  { href: "/matches", label: "Matched jobs", icon: Target },
  { href: "/applications", label: "Applications", icon: Layers },
  { href: "/review", label: "Review queue", icon: Inbox, badge: "review" },
  { href: "/responses", label: "Employer responses", icon: Mail },
];

const NAV_PROFILE: NavItem[] = [
  { href: "/cv", label: "My CV", icon: FileText },
  { href: "/preferences", label: "Job preferences", icon: SlidersHorizontal },
  { href: "/integrations", label: "Integrations", icon: Link2 },
  { href: "/settings", label: "Settings", icon: Settings },
];

function NavLink({
  item,
  active,
  count,
}: {
  item: NavItem;
  active: boolean;
  count?: number;
}) {
  const Icon = item.icon;
  return (
    <Link
      href={item.href}
      className={cn(
        "flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] font-medium transition-colors",
        active
          ? "bg-brand-50 text-brand-700"
          : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
      )}
    >
      <Icon
        className={cn("h-[17px] w-[17px]", active ? "text-brand-600" : "text-slate-500")}
        strokeWidth={1.8}
      />
      <span className="flex-1">{item.label}</span>
      {!!count && (
        <span className="flex h-5 min-w-5 items-center justify-center rounded-full bg-brand-600 px-1.5 text-[10px] font-semibold text-white">
          {count > 99 ? "99+" : count}
        </span>
      )}
    </Link>
  );
}

function SectionLabel({ children }: { children: React.ReactNode }) {
  return (
    <p className="mb-1.5 px-3 text-[10px] font-semibold uppercase tracking-[0.12em] text-slate-400">
      {children}
    </p>
  );
}

export function Sidebar() {
  const pathname = usePathname();
  const workspace = useWorkspace({ live: true });
  const isActive = (href: string) => pathname === href || pathname.startsWith(href + "/");

  return (
    <aside className="sticky top-0 flex h-screen w-[232px] shrink-0 flex-col border-r border-line bg-white">
      <div className="px-5 pb-2 pt-5">
        <Link href="/overview" className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-600 text-[13px] font-bold tracking-tight text-white">
            CO
          </div>
          <div>
            <div className="text-[14px] font-semibold leading-none tracking-tight text-slate-900">
              CareerOS
            </div>
            <div className="mt-1 text-[9.5px] font-semibold uppercase tracking-[0.2em] text-slate-400">
              Autopilot
            </div>
          </div>
        </Link>
      </div>

      <nav className="sidebar-scroll flex-1 overflow-y-auto px-3 pb-4 pt-4">
        <SectionLabel>Workspace</SectionLabel>
        <ul className="space-y-0.5">
          {NAV_WORKSPACE.map((item) => (
            <li key={item.href}>
              <NavLink
                item={item}
                active={isActive(item.href)}
                count={item.badge === "review" ? workspace?.reviewCount : undefined}
              />
            </li>
          ))}
        </ul>

        <div className="mt-6">
          <SectionLabel>My profile</SectionLabel>
          <ul className="space-y-0.5">
            {NAV_PROFILE.map((item) => (
              <li key={item.href}>
                <NavLink item={item} active={isActive(item.href)} />
              </li>
            ))}
          </ul>
        </div>
      </nav>

      <div className="p-3">
        <Link
          href="/settings"
          className="flex items-center gap-2.5 rounded-xl border border-line px-3 py-2.5 transition hover:bg-slate-50"
        >
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-brand-50 text-[11px] font-semibold text-brand-700">
            {initials(workspace?.name || "", workspace?.email)}
          </span>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-[13px] font-semibold text-slate-900">
              {shortName(workspace?.name || "") || workspace?.email || "Account"}
            </span>
            <span className="block truncate text-[11px] text-slate-500">
              {workspace?.email || "Personal workspace"}
            </span>
          </span>
          <ChevronDown className="h-4 w-4 text-slate-400" />
        </Link>
      </div>
    </aside>
  );
}
