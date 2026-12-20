"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  Briefcase,
  Check,
  Globe2,
  Loader2,
  MapPin,
  PoundSterling,
  RefreshCw,
  Shield,
  SlidersHorizontal,
  Sparkles,
  Target,
  X,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ErrorBanner } from "@/components/ui";
import { preferencesApi, profileApi } from "@/lib/api";
import { useLiveRefresh } from "@/lib/useLiveRefresh";
import { cn } from "@/lib/utils";

type Prefs = {
  job_titles: string[];
  preferred_countries: string[];
  preferred_locations: string[];
  excluded_locations: string[];
  min_salary: number | null;
  max_salary: number | null;
  salary_currency: string;
  employment_types: string[];
  remote_preferences: string[];
  willing_to_relocate: boolean;
  requires_sponsorship: boolean | null;
  accept_sponsorship_roles: boolean;
  min_match_score: number;
  excluded_companies: string[];
  keywords_include: string[];
  keywords_exclude: string[];
};

type VerifiedAnswers = {
  right_to_work: { authorized?: boolean; answer?: string };
  visa_sponsorship: { requires_sponsorship?: boolean };
  criminal_history: { has_conviction?: boolean; answer?: string };
  demographic: { default?: string };
  screening: {
    has_relevant_experience?: boolean;
    worked_in_care?: boolean;
    willing_to_relocate?: boolean;
    available_20_to_40_hours?: boolean;
    available_weekends?: boolean;
    confirm_declarations?: boolean;
  };
  custom?: Record<string, string>;
};

const DEFAULT_VERIFIED_ANSWERS: VerifiedAnswers = {
  right_to_work: { authorized: true },
  visa_sponsorship: { requires_sponsorship: true },
  criminal_history: { has_conviction: false },
  demographic: { default: "Prefer not to say" },
  screening: {
    has_relevant_experience: true,
    worked_in_care: true,
    willing_to_relocate: true,
    available_20_to_40_hours: true,
    available_weekends: true,
    confirm_declarations: true,
  },
  custom: {},
};

const REMOTE_OPTIONS = [
  { value: "remote", label: "Remote" },
  { value: "hybrid", label: "Hybrid" },
  { value: "onsite", label: "Onsite" },
  { value: "any", label: "Any" },
];

const EMPLOYMENT_OPTIONS = [
  { value: "full-time", label: "Full-time" },
  { value: "part-time", label: "Part-time" },
  { value: "contract", label: "Contract" },
];

const POPULAR_COUNTRIES = [
  "United Kingdom",
  "United States",
  "Canada",
  "Ireland",
  "Germany",
  "Netherlands",
  "Australia",
  "United Arab Emirates",
];

const ALL_COUNTRIES = [
  "United Kingdom",
  "United States",
  "Canada",
  "Ireland",
  "Germany",
  "Netherlands",
  "France",
  "Spain",
  "Italy",
  "Switzerland",
  "Sweden",
  "Norway",
  "Denmark",
  "Finland",
  "Belgium",
  "Austria",
  "Portugal",
  "Poland",
  "Australia",
  "New Zealand",
  "Singapore",
  "United Arab Emirates",
  "Saudi Arabia",
  "Qatar",
  "India",
  "Japan",
  "South Korea",
  "South Africa",
  "Nigeria",
  "Kenya",
  "Brazil",
  "Mexico",
  "Worldwide",
];

const COMMON_ROLES = [
  // Care & health
  "Care Assistant",
  "Senior Care Assistant",
  "Healthcare Assistant",
  "Support Worker",
  "Senior Support Worker",
  "Home Care Worker",
  "Carer",
  "Care Worker",
  "Residential Care Worker",
  "Personal Assistant",
  "Nursing Assistant",
  "Healthcare Support Worker",
  "Care Coordinator",
  "Activities Coordinator",
  "Community Support Worker",
  "Learning Disability Support Worker",
  "Mental Health Support Worker",
  "Registered Nurse",
  "Pharmacy Assistant",
  "Dental Nurse",
  "Physiotherapy Assistant",
  "Medical Receptionist",
  // Customer support & admin
  "Customer Support Specialist",
  "Customer Service Representative",
  "Customer Success Manager",
  "Customer Support Agent",
  "Call Centre Agent",
  "Technical Support Engineer",
  "Helpdesk Analyst",
  "IT Support Engineer",
  "Receptionist",
  "Administrator",
  "Administrative Assistant",
  "Office Administrator",
  "Executive Assistant",
  "Data Entry Clerk",
  "Team Assistant",
  "Operations Assistant",
  // Sales, marketing & HR
  "Sales Representative",
  "Sales Advisor",
  "Account Executive",
  "Business Development Representative",
  "Marketing Executive",
  "Marketing Coordinator",
  "Social Media Manager",
  "Content Writer",
  "Recruiter",
  "HR Assistant",
  "HR Advisor",
  "Payroll Administrator",
  // Finance & legal
  "Accounts Assistant",
  "Accounts Payable Clerk",
  "Bookkeeper",
  "Finance Analyst",
  "Financial Advisor",
  "Credit Controller",
  "Legal Assistant",
  // Hospitality, retail & food
  "Receptionist",
  "Hotel Receptionist",
  "Waiter",
  "Chef",
  "Barista",
  "Cleaner",
  "Retail Assistant",
  "Store Manager",
  "Shop Assistant",
  "Warehouse Operative",
  "Delivery Driver",
  "Driver",
  // Education & childcare
  "Teaching Assistant",
  "Nursery Assistant",
  "Childminder",
  "Tutor",
  "Teacher",
  "Lecturer",
  // Trades & logistics
  "Electrician",
  "Plumber",
  "Construction Worker",
  "Logistics Coordinator",
  "Supply Chain Analyst",
  "Forklift Operator",
  // Engineering & tech
  "Software Engineer",
  "Senior Software Engineer",
  "Staff Software Engineer",
  "Backend Engineer",
  "Frontend Engineer",
  "Full Stack Engineer",
  "Python Developer",
  "Node.js Developer",
  "TypeScript Developer",
  "React Developer",
  "Next.js Developer",
  "Java Developer",
  "Go Developer",
  "DevOps Engineer",
  "Cloud Engineer",
  "Platform Engineer",
  "Site Reliability Engineer",
  "Infrastructure Engineer",
  "AI Engineer",
  "Machine Learning Engineer",
  "Applied AI Engineer",
  "MLOps Engineer",
  "Data Engineer",
  "Analytics Engineer",
  "Data Scientist",
  "Data Analyst",
  "Mobile Engineer",
  "iOS Developer",
  "Android Developer",
  "React Native Developer",
  "QA Engineer",
  "SDET",
  "Test Automation Engineer",
  "Security Engineer",
  "Application Security Engineer",
  "Solutions Architect",
  "Engineering Manager",
  "Tech Lead",
  "Product Manager",
  "Technical Product Manager",
  "Product Designer",
  "UX Designer",
  "UI/UX Designer",
  "Project Manager",
  "Scrum Master",
  "Business Analyst",
  "Operations Manager",
  "General Manager",
];

// De-duplicate while preserving order (some titles appear in more than one group)
const UNIQUE_COMMON_ROLES = Array.from(new Set(COMMON_ROLES));

function listToStr(v: string[] = []) {
  return v.join(", ");
}

function strToList(v: string) {
  return v
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

function toggleValue(list: string[], value: string) {
  return list.includes(value) ? list.filter((v) => v !== value) : [...list, value];
}

function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <div>
      <label className="mb-1.5 block text-[13px] font-medium text-slate-900">{label}</label>
      {hint && <p className="mb-2 text-[12px] text-ink-muted">{hint}</p>}
      {children}
    </div>
  );
}

function TextInput(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...props}
      className={cn(
        "h-11 w-full rounded-xl border border-line bg-[#fafbfc] px-3.5 text-[14px] text-slate-900 placeholder:text-ink-muted focus:border-[#2557e6]/40 focus:bg-white focus:outline-none disabled:opacity-60",
        props.className
      )}
    />
  );
}

function ChipGroup({
  options,
  value,
  onChange,
}: {
  options: { value: string; label: string }[];
  value: string[];
  onChange: (next: string[]) => void;
}) {
  return (
    <div className="flex flex-wrap gap-2">
      {options.map((opt) => {
        const active = value.includes(opt.value);
        return (
          <button
            key={opt.value}
            type="button"
            onClick={() => onChange(toggleValue(value, opt.value))}
            className={cn(
              "inline-flex h-9 items-center rounded-xl border px-3.5 text-[12px] font-semibold transition",
              active
                ? "border-[#2557e6] bg-[#2557e6] text-white"
                : "border-line bg-white text-ink-secondary hover:border-[#c5cbd4] hover:text-slate-900"
            )}
          >
            {active && <Check className="mr-1.5 h-3 w-3" strokeWidth={3} />}
            {opt.label}
          </button>
        );
      })}
    </div>
  );
}

function RoleAutocomplete({
  value,
  suggestedFromCv,
  onChange,
}: {
  value: string[];
  suggestedFromCv: string[];
  onChange: (next: string[]) => void;
}) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);

  const cvSet = useMemo(
    () => new Set(suggestedFromCv.map((r) => r.toLowerCase())),
    [suggestedFromCv]
  );

  const selectedSet = useMemo(
    () => new Set(value.map((r) => r.toLowerCase())),
    [value]
  );

  const candidates = useMemo(() => {
    const merged: string[] = [];
    const seen = new Set<string>();
    for (const r of [...suggestedFromCv, ...UNIQUE_COMMON_ROLES]) {
      const k = r.toLowerCase();
      if (!seen.has(k) && !selectedSet.has(k)) {
        seen.add(k);
        merged.push(r);
      }
    }
    const q = query.trim().toLowerCase();
    if (!q) return merged.slice(0, 60);
    return merged.filter((r) => r.toLowerCase().includes(q)).slice(0, 60);
  }, [suggestedFromCv, selectedSet, query]);

  function addRole(role: string) {
    const clean = role.trim();
    if (!clean) return;
    if (!selectedSet.has(clean.toLowerCase())) {
      onChange([...value, clean]);
    }
    setQuery("");
  }

  function removeRole(role: string) {
    onChange(value.filter((r) => r !== role));
  }

  return (
    <div className="space-y-2.5">
      {value.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {value.map((role) => (
            <span
              key={role}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#2557e6] px-3 py-1.5 text-[12px] font-semibold text-white"
            >
              {role}
              <button
                type="button"
                onClick={() => removeRole(role)}
                aria-label={`Remove ${role}`}
                className="rounded-full p-0.5 text-white/75 transition hover:bg-white/15 hover:text-white"
              >
                <X className="h-3 w-3" />
              </button>
            </span>
          ))}
        </div>
      )}

      <div className="relative">
        <TextInput
          value={query}
          onFocus={() => setOpen(true)}
          onBlur={() => setTimeout(() => setOpen(false), 150)}
          onChange={(e) => {
            setQuery(e.target.value);
            setOpen(true);
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              if (candidates.length > 0 && query.trim()) {
                const exact = candidates.find(
                  (c) => c.toLowerCase() === query.trim().toLowerCase()
                );
                addRole(exact || query);
              } else if (query.trim()) {
                addRole(query);
              }
            }
          }}
          placeholder="Type to search or add a job title (press Enter)…"
        />

        {open && (candidates.length > 0 || query.trim()) && (
          <div className="absolute z-20 mt-1.5 max-h-60 w-full overflow-y-auto rounded-xl border border-line bg-white p-1.5 shadow-[0_8px_24px_rgba(12,18,34,0.12)]">
            {candidates.map((role) => (
              <button
                key={role}
                type="button"
                onMouseDown={(e) => {
                  e.preventDefault();
                  addRole(role);
                }}
                className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-[13px] font-medium text-slate-900 transition hover:bg-[#f4f6f8]"
              >
                <span>{role}</span>
                {cvSet.has(role.toLowerCase()) && (
                  <span className="rounded-full bg-[#eff4ff] px-2 py-0.5 text-[10px] font-semibold text-[#2557e6]">
                    From CV
                  </span>
                )}
              </button>
            ))}
            {query.trim() &&
              !candidates.some(
                (c) => c.toLowerCase() === query.trim().toLowerCase()
              ) &&
              !selectedSet.has(query.trim().toLowerCase()) && (
                <button
                  type="button"
                  onMouseDown={(e) => {
                    e.preventDefault();
                    addRole(query);
                  }}
                  className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-[13px] font-medium text-[#2557e6] transition hover:bg-[#f5f8ff]"
                >
                  <span>Add &ldquo;{query.trim()}&rdquo;</span>
                  <span className="text-[11px] text-ink-muted">Enter</span>
                </button>
              )}
          </div>
        )}
      </div>
    </div>
  );
}

function CountryAutocomplete({
  value,
  onChange,
}: {
  value: string[];
  onChange: (next: string[]) => void;
}) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);

  const selectedSet = useMemo(
    () => new Set(value.map((c) => c.toLowerCase())),
    [value]
  );

  const candidates = useMemo(() => {
    const remaining = ALL_COUNTRIES.filter((c) => !selectedSet.has(c.toLowerCase()));
    const q = query.trim().toLowerCase();
    if (!q) return remaining;
    return remaining.filter((c) => c.toLowerCase().includes(q));
  }, [selectedSet, query]);

  function addCountry(country: string) {
    const clean = country.trim();
    if (!clean) return;
    if (!selectedSet.has(clean.toLowerCase())) {
      onChange([...value, clean]);
    }
    setQuery("");
  }

  function removeCountry(country: string) {
    onChange(value.filter((c) => c !== country));
  }

  return (
    <div className="space-y-2.5">
      {value.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {value.map((country) => (
            <span
              key={country}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#2557e6] px-3 py-1.5 text-[12px] font-semibold text-white"
            >
              {country}
              <button
                type="button"
                onClick={() => removeCountry(country)}
                aria-label={`Remove ${country}`}
                className="rounded-full p-0.5 text-white/75 transition hover:bg-white/15 hover:text-white"
              >
                <X className="h-3 w-3" />
              </button>
            </span>
          ))}
        </div>
      )}

      <div className="relative">
        <TextInput
          value={query}
          onFocus={() => setOpen(true)}
          onBlur={() => setTimeout(() => setOpen(false), 150)}
          onChange={(e) => {
            setQuery(e.target.value);
            setOpen(true);
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              if (candidates.length > 0 && query.trim()) {
                const exact = candidates.find(
                  (c) => c.toLowerCase() === query.trim().toLowerCase()
                );
                addCountry(exact || query);
              } else if (query.trim()) {
                addCountry(query);
              }
            }
          }}
          placeholder="Search or add a country (press Enter)…"
        />

        {open && (candidates.length > 0 || query.trim()) && (
          <div className="absolute z-20 mt-1.5 max-h-60 w-full overflow-y-auto rounded-xl border border-line bg-white p-1.5 shadow-[0_8px_24px_rgba(12,18,34,0.12)]">
            {candidates.map((country) => (
              <button
                key={country}
                type="button"
                onMouseDown={(e) => {
                  e.preventDefault();
                  addCountry(country);
                }}
                className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-[13px] font-medium text-slate-900 transition hover:bg-[#f4f6f8]"
              >
                <span>{country}</span>
              </button>
            ))}
            {query.trim() &&
              !candidates.some(
                (c) => c.toLowerCase() === query.trim().toLowerCase()
              ) &&
              !selectedSet.has(query.trim().toLowerCase()) && (
                <button
                  type="button"
                  onMouseDown={(e) => {
                    e.preventDefault();
                    addCountry(query);
                  }}
                  className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-[13px] font-medium text-[#2557e6] transition hover:bg-[#f5f8ff]"
                >
                  <span>Add &ldquo;{query.trim()}&rdquo;</span>
                  <span className="text-[11px] text-ink-muted">Enter</span>
                </button>
              )}
          </div>
        )}
      </div>

      <div className="flex flex-wrap gap-1.5">
        {POPULAR_COUNTRIES.filter((c) => !selectedSet.has(c.toLowerCase())).map(
          (country) => (
            <button
              key={country}
              type="button"
              onClick={() => addCountry(country)}
              className="inline-flex h-7 items-center rounded-lg border border-line bg-[#fafbfc] px-2.5 text-[11px] font-medium text-ink-secondary transition hover:border-[#c5cbd4] hover:bg-white hover:text-slate-900"
            >
              + {country}
            </button>
          )
        )}
      </div>
    </div>
  );
}

function Section({
  icon: Icon,
  title,
  description,
  children,
}: {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  description: string;
  children: React.ReactNode;
}) {
  return (
    <section className="overflow-hidden rounded-2xl border border-line bg-white shadow-tile">
      <div className="flex items-start gap-3 border-b border-[#eef0f3] px-5 py-4">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#f4f6f8] text-slate-900">
          <Icon className="h-4 w-4" />
        </div>
        <div>
          <h2 className="text-[15px] font-semibold text-slate-900">{title}</h2>
          <p className="mt-0.5 text-[13px] text-ink-secondary">{description}</p>
        </div>
      </div>
      <div className="space-y-5 px-5 py-5">{children}</div>
    </section>
  );
}

export default function PreferencesPage() {
  const [prefs, setPrefs] = useState<Prefs | null>(null);
  const [verifiedAnswers, setVerifiedAnswers] = useState<VerifiedAnswers>(
    DEFAULT_VERIFIED_ANSWERS
  );
  const [hasProfile, setHasProfile] = useState(false);
  const [suggestedRoles, setSuggestedRoles] = useState<string[]>([]);
  const [hasCv, setHasCv] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  async function load(silent = false) {
    if (!silent) {
      setLoading(true);
      setError("");
    }
    try {
      const [p, sr, prof] = await Promise.all([
        preferencesApi.get() as Promise<Prefs>,
        preferencesApi
          .suggestedRoles()
          .catch(() => ({ suggested_roles: [], has_cv: false })) as Promise<{
          suggested_roles: string[];
          has_cv: boolean;
        }>,
        profileApi
          .get()
          .catch(() => null) as Promise<{ verified_answers?: VerifiedAnswers } | null>,
      ]);
      setPrefs({
        ...p,
        preferred_countries: p.preferred_countries || [],
      });
      if (prof?.verified_answers) {
        setHasProfile(true);
        setVerifiedAnswers({
          right_to_work: {
            ...DEFAULT_VERIFIED_ANSWERS.right_to_work,
            ...(prof.verified_answers.right_to_work || {}),
          },
          visa_sponsorship: {
            ...DEFAULT_VERIFIED_ANSWERS.visa_sponsorship,
            ...(prof.verified_answers.visa_sponsorship || {}),
          },
          criminal_history: {
            ...DEFAULT_VERIFIED_ANSWERS.criminal_history,
            ...(prof.verified_answers.criminal_history || {}),
          },
          demographic: {
            ...DEFAULT_VERIFIED_ANSWERS.demographic,
            ...(prof.verified_answers.demographic || {}),
          },
          screening: {
            ...DEFAULT_VERIFIED_ANSWERS.screening,
            ...(prof.verified_answers.screening || {}),
          },
          custom: prof.verified_answers.custom || {},
        });
      }
      setSuggestedRoles(sr.suggested_roles || []);
      setHasCv(Boolean(sr.has_cv));
    } catch (e) {
      if (!silent) {
        setError(e instanceof Error ? e.message : "Failed to load preferences");
      }
    } finally {
      if (!silent) setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  useLiveRefresh(
    () => {
      const tag = document.activeElement?.tagName;
      if (saving || tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") {
        return;
      }
      return load(true);
    },
    { intervalMs: 8000 }
  );

  const summary = useMemo(() => {
    if (!prefs) {
      return { titles: 0, countries: 0, locations: 0, matchPct: 0, salary: "—" };
    }
    const salary =
      prefs.min_salary != null
        ? `${prefs.salary_currency || "£"} ${prefs.min_salary.toLocaleString()}+`
        : "Not set";
    return {
      titles: prefs.job_titles.length,
      countries: (prefs.preferred_countries || []).length,
      locations: prefs.preferred_locations.length,
      matchPct: Math.round((prefs.min_match_score || 0) * 100),
      salary,
    };
  }, [prefs]);

  async function onSave(e: FormEvent) {
    e.preventDefault();
    if (!prefs) return;
    setError("");
    setSaved(false);
    setSaving(true);
    try {
      const updated = (await preferencesApi.update(prefs)) as Prefs;
      setPrefs(updated);
      if (hasProfile) {
        await profileApi.update({
          verified_answers: {
            ...verifiedAnswers,
            visa_sponsorship: {
              ...verifiedAnswers.visa_sponsorship,
              requires_sponsorship:
                prefs.requires_sponsorship ??
                verifiedAnswers.visa_sponsorship.requires_sponsorship ??
                true,
            },
            screening: {
              ...verifiedAnswers.screening,
              willing_to_relocate: prefs.willing_to_relocate,
            },
          },
        });
      }
      setSaved(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  }

  return (
    <AppShell>
      <div className="relative">

        <div className="relative space-y-6">
          <div className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
            <div className="max-w-2xl">
              <h1 className="text-[26px] font-semibold leading-tight tracking-[-0.02em] text-slate-900">
                Job Preferences
              </h1>
              <p className="mt-1 max-w-xl text-[14px] leading-relaxed text-slate-500">
                Define titles, locations, salary floor, remote style, and match threshold.
                Autopilot uses these filters before preparing applications.
              </p>
            </div>

            <div className="flex items-center gap-2 self-start lg:self-auto">
              <Link
                href="/matches"
                className="inline-flex h-10 items-center gap-2 rounded-xl border border-line bg-white px-3.5 text-[13px] font-semibold text-slate-900 shadow-tile transition hover:bg-[#f8f9fb]"
              >
                <Sparkles className="h-3.5 w-3.5 text-ink-muted" />
                Matched Jobs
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

          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {[
              {
                label: "Target titles",
                value: summary.titles,
                hint: "Roles you want",
              },
              {
                label: "Countries & locations",
                value: summary.countries + summary.locations,
                hint:
                  summary.countries > 0
                    ? `${summary.countries} ${summary.countries === 1 ? "country" : "countries"}, ${summary.locations} ${summary.locations === 1 ? "location" : "locations"}`
                    : "Preferred places",
              },
              {
                label: "Salary floor",
                value: summary.salary,
                hint: "Minimum compensation",
              },
              {
                label: "Match threshold",
                value: `${summary.matchPct}%`,
                hint: "Auto-apply bar",
              },
            ].map((s) => (
              <div
                key={s.label}
                className={cn(
                  "relative overflow-hidden rounded-2xl border border-line bg-white p-4 shadow-tile"
                )}
              >
                <p className="text-[12px] font-medium text-ink-muted">{s.label}</p>
                <p className="mt-2 text-[1.65rem] font-semibold tabular-nums tracking-tight text-slate-900">
                  {s.value}
                </p>
                <p className="mt-1 text-[12px] text-ink-muted">{s.hint}</p>
              </div>
            ))}
          </div>

          <ErrorBanner message={error} />
          {saved && (
            <div className="flex items-center gap-2 rounded-2xl border border-[#dbe6fe] bg-[#f5f8ff] px-4 py-3 text-[13px] font-medium text-[#2557e6]">
              <Check className="h-4 w-4" strokeWidth={2.5} />
              Preferences saved. Matching will use the updated rules.
            </div>
          )}

          {loading && !prefs ? (
            <div className="flex h-72 flex-col items-center justify-center gap-3 rounded-2xl border border-line bg-white text-[14px] text-ink-muted shadow-tile">
              <Loader2 className="h-5 w-5 animate-spin" />
              Loading preferences…
            </div>
          ) : prefs ? (
            <form onSubmit={onSave} className="space-y-4 pb-24">
              <div className="grid gap-4 xl:grid-cols-2">
                <Section
                  icon={Briefcase}
                  title="Target roles"
                  description="Select multiple roles based on your CV or add custom titles."
                >
                  {suggestedRoles.length > 0 && (
                    <Field
                      label="Suggested roles from your CV"
                      hint="Click to select or deselect multiple roles Autopilot should check."
                    >
                      <div className="mb-2 flex items-center gap-3 text-[12px]">
                        <button
                          type="button"
                          onClick={() =>
                            setPrefs({
                              ...prefs,
                              job_titles: Array.from(
                                new Set([...prefs.job_titles, ...suggestedRoles])
                              ),
                            })
                          }
                          className="font-semibold text-[#2557e6] hover:underline"
                        >
                          Select all ({suggestedRoles.length})
                        </button>
                        {prefs.job_titles.length > 0 && (
                          <button
                            type="button"
                            onClick={() => setPrefs({ ...prefs, job_titles: [] })}
                            className="font-medium text-ink-muted hover:text-slate-900"
                          >
                            Clear
                          </button>
                        )}
                      </div>
                      <ChipGroup
                        options={suggestedRoles.map((r) => ({ value: r, label: r }))}
                        value={prefs.job_titles}
                        onChange={(job_titles) => setPrefs({ ...prefs, job_titles })}
                      />
                    </Field>
                  )}
                  {!hasCv && suggestedRoles.length === 0 && (
                    <p className="text-[12px] text-ink-muted">
                      Upload your CV on the{" "}
                      <Link href="/cv" className="font-semibold text-[#2557e6] underline">
                        CV &amp; Profile
                      </Link>{" "}
                      page to get suggested roles automatically.
                    </p>
                  )}
                  <Field
                    label="Preferred job titles"
                    hint="Search and select roles, or type any custom title and press Enter."
                  >
                    <RoleAutocomplete
                      value={prefs.job_titles}
                      suggestedFromCv={suggestedRoles}
                      onChange={(job_titles) => setPrefs({ ...prefs, job_titles })}
                    />
                  </Field>
                  <Field label="Employment types">
                    <ChipGroup
                      options={EMPLOYMENT_OPTIONS}
                      value={prefs.employment_types}
                      onChange={(employment_types) => setPrefs({ ...prefs, employment_types })}
                    />
                  </Field>
                </Section>

                <Section
                  icon={MapPin}
                  title="Country & location"
                  description="Countries, cities, regions, or remote areas you want to target."
                >
                  <Field
                    label="Preferred countries"
                    hint="Select one or more countries where you want to work."
                  >
                    <CountryAutocomplete
                      value={prefs.preferred_countries || []}
                      onChange={(preferred_countries) =>
                        setPrefs({ ...prefs, preferred_countries })
                      }
                    />
                  </Field>
                  <Field label="Preferred cities or regions" hint="Comma-separated">
                    <TextInput
                      value={listToStr(prefs.preferred_locations)}
                      onChange={(e) =>
                        setPrefs({
                          ...prefs,
                          preferred_locations: strToList(e.target.value),
                        })
                      }
                      placeholder="London, Manchester, Remote"
                    />
                  </Field>
                  <Field label="Excluded locations" hint="Optional — skip these places">
                    <TextInput
                      value={listToStr(prefs.excluded_locations || [])}
                      onChange={(e) =>
                        setPrefs({
                          ...prefs,
                          excluded_locations: strToList(e.target.value),
                        })
                      }
                      placeholder="Onsite only overseas hubs"
                    />
                  </Field>
                  <label className="flex items-center gap-3 rounded-xl border border-[#e8eaee] bg-[#fafbfc] px-3.5 py-3 text-[13px] text-slate-900">
                    <input
                      type="checkbox"
                      checked={!!prefs.willing_to_relocate}
                      onChange={(e) =>
                        setPrefs({ ...prefs, willing_to_relocate: e.target.checked })
                      }
                      className="h-4 w-4 rounded border-[#c5cbd4] text-[#2557e6] focus:ring-[#2557e6]/30"
                    />
                    Willing to relocate for the right role
                  </label>
                </Section>

                <Section
                  icon={PoundSterling}
                  title="Compensation"
                  description="Salary floor used when scoring and filtering roles."
                >
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field label="Minimum salary">
                      <TextInput
                        type="number"
                        value={prefs.min_salary ?? ""}
                        onChange={(e) =>
                          setPrefs({
                            ...prefs,
                            min_salary: e.target.value ? Number(e.target.value) : null,
                          })
                        }
                        placeholder="70000"
                      />
                    </Field>
                    <Field label="Currency">
                      <TextInput
                        value={prefs.salary_currency}
                        onChange={(e) =>
                          setPrefs({ ...prefs, salary_currency: e.target.value })
                        }
                        placeholder="GBP"
                      />
                    </Field>
                  </div>
                </Section>

                <Section
                  icon={Globe2}
                  title="Work style"
                  description="Remote, hybrid, or onsite preferences for discovery."
                >
                  <Field label="Remote preferences">
                    <ChipGroup
                      options={REMOTE_OPTIONS}
                      value={prefs.remote_preferences}
                      onChange={(remote_preferences) =>
                        setPrefs({ ...prefs, remote_preferences })
                      }
                    />
                  </Field>
                </Section>

                <Section
                  icon={Target}
                  title="Match threshold"
                  description="Roles below this score stay out of Autopilot prepare flows."
                >
                  <Field
                    label={`Minimum match score · ${Math.round(prefs.min_match_score * 100)}%`}
                  >
                    <input
                      type="range"
                      min={0}
                      max={100}
                      step={5}
                      value={Math.round(prefs.min_match_score * 100)}
                      onChange={(e) =>
                        setPrefs({
                          ...prefs,
                          min_match_score: Number(e.target.value) / 100,
                        })
                      }
                      className="h-2 w-full cursor-pointer appearance-none rounded-full bg-[#e8eaee] accent-[#2557e6]"
                    />
                    <div className="mt-2 flex justify-between text-[11px] text-ink-muted">
                      <span>0%</span>
                      <span>50%</span>
                      <span>100%</span>
                    </div>
                  </Field>
                </Section>

                <Section
                  icon={SlidersHorizontal}
                  title="Keywords & exclusions"
                  description="Boost or block roles by company and keyword signals."
                >
                  <Field label="Excluded companies">
                    <TextInput
                      value={listToStr(prefs.excluded_companies)}
                      onChange={(e) =>
                        setPrefs({
                          ...prefs,
                          excluded_companies: strToList(e.target.value),
                        })
                      }
                      placeholder="Acme Corp, Rival Ltd"
                    />
                  </Field>
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field label="Include keywords">
                      <TextInput
                        value={listToStr(prefs.keywords_include)}
                        onChange={(e) =>
                          setPrefs({
                            ...prefs,
                            keywords_include: strToList(e.target.value),
                          })
                        }
                        placeholder="Python, TypeScript, AI"
                      />
                    </Field>
                    <Field label="Exclude keywords">
                      <TextInput
                        value={listToStr(prefs.keywords_exclude)}
                        onChange={(e) =>
                          setPrefs({
                            ...prefs,
                            keywords_exclude: strToList(e.target.value),
                          })
                        }
                        placeholder="Unpaid, Internship"
                      />
                    </Field>
                  </div>
                </Section>
              </div>

              <Section
                icon={Shield}
                title="Sponsorship"
                description="Right-to-work context for eligibility filtering."
              >
                <div className="grid gap-4 lg:grid-cols-[1fr_auto] lg:items-end">
                  <Field label="Do you require sponsorship?">
                    <select
                      value={
                        prefs.requires_sponsorship === null
                          ? ""
                          : prefs.requires_sponsorship
                            ? "yes"
                            : "no"
                      }
                      onChange={(e) =>
                        setPrefs({
                          ...prefs,
                          requires_sponsorship:
                            e.target.value === "" ? null : e.target.value === "yes",
                        })
                      }
                      className="h-11 w-full rounded-xl border border-line bg-[#fafbfc] px-3.5 text-[14px] text-slate-900 focus:border-[#2557e6]/40 focus:bg-white focus:outline-none"
                    >
                      <option value="">Not set</option>
                      <option value="no">I do not require sponsorship</option>
                      <option value="yes">I require sponsorship</option>
                    </select>
                  </Field>
                  <label className="flex h-11 items-center gap-3 rounded-xl border border-[#e8eaee] bg-[#fafbfc] px-3.5 text-[13px] text-slate-900">
                    <input
                      type="checkbox"
                      checked={prefs.accept_sponsorship_roles}
                      onChange={(e) =>
                        setPrefs({
                          ...prefs,
                          accept_sponsorship_roles: e.target.checked,
                        })
                      }
                      className="h-4 w-4 rounded border-[#c5cbd4] text-[#2557e6] focus:ring-[#2557e6]/30"
                    />
                    Consider roles that offer sponsorship
                  </label>
                </div>
              </Section>

              <Section
                icon={Shield}
                title="Screening & sensitive question answers"
                description="Verified answers the agent uses automatically when filling employer application forms."
              >
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {[
                    {
                      key: "has_relevant_experience" as const,
                      label: "Relevant work experience",
                    },
                    {
                      key: "worked_in_care" as const,
                      label: "Worked in care / healthcare",
                    },
                    {
                      key: "available_20_to_40_hours" as const,
                      label: "Available 20–40 hours / week",
                    },
                    {
                      key: "available_weekends" as const,
                      label: "Available weekends / shifts",
                    },
                    {
                      key: "confirm_declarations" as const,
                      label: "Confirm accuracy declarations",
                    },
                  ].map(({ key, label }) => (
                    <label
                      key={key}
                      className="flex h-11 items-center justify-between gap-3 rounded-xl border border-[#e8eaee] bg-[#fafbfc] px-3.5 text-[13px] text-slate-900"
                    >
                      <span>{label}</span>
                      <input
                        type="checkbox"
                        checked={Boolean(verifiedAnswers.screening[key])}
                        onChange={(e) =>
                          setVerifiedAnswers({
                            ...verifiedAnswers,
                            screening: {
                              ...verifiedAnswers.screening,
                              [key]: e.target.checked,
                            },
                          })
                        }
                        className="h-4 w-4 rounded border-[#c5cbd4] text-[#2557e6] focus:ring-[#2557e6]/30"
                      />
                    </label>
                  ))}

                  <label className="flex h-11 items-center justify-between gap-3 rounded-xl border border-[#e8eaee] bg-[#fafbfc] px-3.5 text-[13px] text-slate-900">
                    <span>Right to work in UK</span>
                    <input
                      type="checkbox"
                      checked={verifiedAnswers.right_to_work.authorized !== false}
                      onChange={(e) =>
                        setVerifiedAnswers({
                          ...verifiedAnswers,
                          right_to_work: {
                            ...verifiedAnswers.right_to_work,
                            authorized: e.target.checked,
                          },
                        })
                      }
                      className="h-4 w-4 rounded border-[#c5cbd4] text-[#2557e6] focus:ring-[#2557e6]/30"
                    />
                  </label>

                  <label className="flex h-11 items-center justify-between gap-3 rounded-xl border border-[#e8eaee] bg-[#fafbfc] px-3.5 text-[13px] text-slate-900">
                    <span>Criminal conviction</span>
                    <input
                      type="checkbox"
                      checked={Boolean(verifiedAnswers.criminal_history.has_conviction)}
                      onChange={(e) =>
                        setVerifiedAnswers({
                          ...verifiedAnswers,
                          criminal_history: {
                            ...verifiedAnswers.criminal_history,
                            has_conviction: e.target.checked,
                          },
                        })
                      }
                      className="h-4 w-4 rounded border-[#c5cbd4] text-[#2557e6] focus:ring-[#2557e6]/30"
                    />
                  </label>

                  <Field label="Equal opportunity (EEO) default">
                    <select
                      value={verifiedAnswers.demographic.default || "Prefer not to say"}
                      onChange={(e) =>
                        setVerifiedAnswers({
                          ...verifiedAnswers,
                          demographic: {
                            ...verifiedAnswers.demographic,
                            default: e.target.value,
                          },
                        })
                      }
                      className="h-11 w-full rounded-xl border border-line bg-[#fafbfc] px-3.5 text-[13px] text-slate-900 focus:border-[#2557e6]/40 focus:bg-white focus:outline-none"
                    >
                      <option value="Prefer not to say">Prefer not to say</option>
                      <option value="Decline to self-identify">Decline to self-identify</option>
                    </select>
                  </Field>
                </div>
              </Section>

              <div className="fixed bottom-0 left-0 right-0 z-20 border-t border-line bg-white/95 backdrop-blur lg:left-[232px]">
                <div className="mx-auto flex w-full max-w-[1180px] items-center justify-between gap-3 px-6 py-3 lg:px-8">
                  <p className="hidden text-[12px] text-ink-muted sm:block">
                    Changes apply to Autopilot matching on the next run.
                  </p>
                  <button
                    type="submit"
                    disabled={saving}
                    className="ml-auto inline-flex h-11 items-center gap-2 rounded-xl bg-[#2557e6] px-5 text-[13px] font-semibold text-white transition hover:bg-[#1d46cc] disabled:opacity-60"
                  >
                    {saving ? (
                      <>
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        Saving…
                      </>
                    ) : (
                      <>
                        <Check className="h-3.5 w-3.5" strokeWidth={2.5} />
                        Save preferences
                      </>
                    )}
                  </button>
                </div>
              </div>
            </form>
          ) : null}
        </div>
      </div>
    </AppShell>
  );
}
