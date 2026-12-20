"use client";

import { FormEvent, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import {
  Button,
  Card,
  ErrorBanner,
  Input,
  Label,
  PageHeader,
  TextArea,
} from "@/components/ui";
import { profileApi } from "@/lib/api";
import { useLiveRefresh } from "@/lib/useLiveRefresh";

type Profile = {
  personal: {
    full_name: string;
    email: string;
    phone: string;
    location: string;
    linkedin_url: string;
    right_to_work_countries: string[];
    requires_sponsorship: boolean | null;
  };
  professional_summary: string;
  skills: string[];
  employment_history: Array<Record<string, unknown>>;
  education: Array<Record<string, unknown>>;
  profile_reviewed: boolean;
  extraction_confidence: number;
  original_cv_filename?: string;
  verified_answers: {
    right_to_work: Record<string, unknown>;
    visa_sponsorship: Record<string, unknown>;
  };
};

export default function CVPage() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [uploading, setUploading] = useState(false);
  const [saving, setSaving] = useState(false);

  async function load() {
    try {
      const p = (await profileApi.get()) as Profile;
      setProfile(p);
    } catch {
      setProfile(null);
    }
  }

  useEffect(() => {
    load();
  }, []);

  useLiveRefresh(
    () => {
      const tag = document.activeElement?.tagName;
      if (uploading || saving || tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") {
        return;
      }
      return load();
    },
    { intervalMs: 8000 }
  );

  async function onUpload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const input = (e.target as HTMLFormElement).elements.namedItem("cv") as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    setUploading(true);
    setError("");
    setMessage("");
    try {
      const res = (await profileApi.uploadCv(file)) as { profile: Profile; message: string };
      setProfile(res.profile);
      setMessage(res.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  }

  async function save(e: FormEvent) {
    e.preventDefault();
    if (!profile) return;
    setSaving(true);
    setError("");
    try {
      const updated = (await profileApi.update({
        personal: profile.personal,
        professional_summary: profile.professional_summary,
        skills: profile.skills,
        profile_reviewed: true,
        verified_answers: {
          ...profile.verified_answers,
          right_to_work: {
            countries: profile.personal.right_to_work_countries,
          },
          visa_sponsorship: {
            requires_sponsorship: profile.personal.requires_sponsorship,
          },
        },
      })) as Profile;
      setProfile(updated);
      setMessage("Profile saved. Marked as reviewed.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  }

  return (
    <AppShell>
      <PageHeader
        eyebrow="Profile"
        title="My CV"
        description="Upload your CV. Review extracted data — CareerOS never fabricates experience."
      />
      <ErrorBanner message={error} />
      {message && (
        <div className="mb-4 rounded-md border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {message}
        </div>
      )}

      <Card className="mb-6">
        <h2 className="mb-3 font-semibold text-slate-900">Upload CV (PDF or DOCX)</h2>
        <form onSubmit={onUpload} className="flex flex-wrap items-end gap-3">
          <div className="flex-1">
            <Label htmlFor="cv">File</Label>
            <Input id="cv" name="cv" type="file" accept=".pdf,.docx" required />
          </div>
          <Button type="submit" disabled={uploading}>
            {uploading ? "Extracting…" : "Upload & extract"}
          </Button>
        </form>
        {profile?.original_cv_filename && (
          <p className="mt-2 text-sm text-slate-500">
            Original preserved: {profile.original_cv_filename} · confidence{" "}
            {(profile.extraction_confidence * 100).toFixed(0)}%
          </p>
        )}
      </Card>

      {profile && (
        <form onSubmit={save} className="space-y-4">
          <Card>
            <h2 className="mb-4 font-semibold text-slate-900">Personal</h2>
            <div className="grid gap-4 sm:grid-cols-2">
              {(
                [
                  ["full_name", "Full name"],
                  ["email", "Email"],
                  ["phone", "Phone"],
                  ["location", "Location"],
                  ["linkedin_url", "LinkedIn URL"],
                ] as const
              ).map(([key, label]) => (
                <div key={key}>
                  <Label>{label}</Label>
                  <Input
                    value={String(profile.personal[key] || "")}
                    onChange={(e) =>
                      setProfile({
                        ...profile,
                        personal: { ...profile.personal, [key]: e.target.value },
                      })
                    }
                  />
                </div>
              ))}
              <div>
                <Label>Right-to-work countries (comma-separated)</Label>
                <Input
                  value={(profile.personal.right_to_work_countries || []).join(", ")}
                  onChange={(e) =>
                    setProfile({
                      ...profile,
                      personal: {
                        ...profile.personal,
                        right_to_work_countries: e.target.value
                          .split(",")
                          .map((s) => s.trim())
                          .filter(Boolean),
                      },
                    })
                  }
                />
              </div>
              <div>
                <Label>Requires sponsorship?</Label>
                <select
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                  value={
                    profile.personal.requires_sponsorship === null
                      ? ""
                      : profile.personal.requires_sponsorship
                        ? "yes"
                        : "no"
                  }
                  onChange={(e) =>
                    setProfile({
                      ...profile,
                      personal: {
                        ...profile.personal,
                        requires_sponsorship:
                          e.target.value === ""
                            ? null
                            : e.target.value === "yes",
                      },
                    })
                  }
                >
                  <option value="">Not verified</option>
                  <option value="no">No</option>
                  <option value="yes">Yes</option>
                </select>
                <p className="mt-1 text-xs text-slate-500">
                  Used to automatically answer visa &amp; sponsorship questions on applications.
                </p>
              </div>
            </div>
          </Card>

          <Card>
            <Label>Professional summary</Label>
            <TextArea
              rows={5}
              value={profile.professional_summary}
              onChange={(e) =>
                setProfile({ ...profile, professional_summary: e.target.value })
              }
            />
            <div className="mt-4">
              <Label>Skills (comma-separated)</Label>
              <Input
                value={profile.skills.join(", ")}
                onChange={(e) =>
                  setProfile({
                    ...profile,
                    skills: e.target.value
                      .split(",")
                      .map((s) => s.trim())
                      .filter(Boolean),
                  })
                }
              />
            </div>
            <p className="mt-4 text-sm text-slate-500">
              Employment: {profile.employment_history?.length || 0} roles · Education:{" "}
              {profile.education?.length || 0} entries
            </p>
          </Card>

          <Button type="submit" disabled={saving}>
            {saving ? "Saving…" : "Save & mark reviewed"}
          </Button>
        </form>
      )}
    </AppShell>
  );
}
