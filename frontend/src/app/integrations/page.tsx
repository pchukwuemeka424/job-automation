"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  Search,
  Check,
  Database,
  HardDrive,
  KeyRound,
  Link2,
  Loader2,
  Mail,
  MessageCircle,
  RefreshCw,
  Send,
  Server,
  ShieldCheck,
  Sparkles,
  Unplug,
  X,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ErrorBanner } from "@/components/ui";
import { integrationsApi } from "@/lib/api";
import { useLiveRefresh } from "@/lib/useLiveRefresh";
import { cn } from "@/lib/utils";

type EmailState = {
  provider?: string;
  connected?: boolean;
  email_address?: string;
};

type TelegramState = {
  provider?: string;
  connected?: boolean;
  chat_id?: string;
  username?: string;
  bot_configured?: boolean;
  bot_username?: string;
};

type IntegrationsData = {
  email?: EmailState;
  telegram?: TelegramState;
  adzuna?: {
    configured?: boolean;
    country?: string;
    active_jobs?: number;
  };
};

type HealthState = Record<string, boolean | string>;

const HEALTH_META: Record<
  string,
  {
    label: string;
    hint: string;
    icon: React.ComponentType<{ className?: string }>;
  }
> = {
  openrouter: {
    label: "OpenRouter AI",
    hint: "Matching & document generation",
    icon: Sparkles,
  },
  mongodb: {
    label: "MongoDB",
    hint: "Primary application data",
    icon: Database,
  },
  redis: {
    label: "Redis / Celery",
    hint: "Background job queue",
    icon: Server,
  },
  r2: {
    label: "Cloudflare R2",
    hint: "CV & document storage",
    icon: HardDrive,
  },
  google_oauth: {
    label: "Google OAuth",
    hint: "Required for Gmail connect",
    icon: KeyRound,
  },
  telegram_bot: {
    label: "Telegram bot",
    hint: "Push alerts to your chat",
    icon: MessageCircle,
  },
  adzuna: {
    label: "Adzuna API",
    hint: "UK job discovery",
    icon: Search,
  },
};

function healthOk(value: boolean | string | undefined) {
  if (typeof value === "boolean") return value;
  if (typeof value === "string") return value.length > 0 && value !== "false";
  return false;
}

export default function IntegrationsPage() {
  const [data, setData] = useState<IntegrationsData | null>(null);
  const [health, setHealth] = useState<HealthState | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [telegramChatId, setTelegramChatId] = useState("");
  const [telegramUsername, setTelegramUsername] = useState("");
  const [telegramBotToken, setTelegramBotToken] = useState("");
  const [detectedBot, setDetectedBot] = useState("");

  async function load(silent = false) {
    if (!silent) {
      setLoading(true);
      setError("");
    }
    try {
      const [list, h] = await Promise.all([
        integrationsApi.list() as Promise<IntegrationsData>,
        integrationsApi.health() as Promise<HealthState>,
      ]);
      setData(list);
      setHealth(h);
      if (!silent && list.telegram?.connected) {
        setTelegramChatId(list.telegram.chat_id || "");
        setTelegramUsername(list.telegram.username || "");
      }
    } catch (e) {
      if (!silent) {
        setError(e instanceof Error ? e.message : "Failed to load integrations");
      }
    } finally {
      if (!silent) setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  useLiveRefresh(() => load(true), { intervalMs: 5000 });

  async function connectEmail() {
    setBusy("gmail");
    setError("");
    try {
      const res = await integrationsApi.connectEmail();
      window.location.href = res.authorization_url;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Connect failed");
      setBusy("");
    }
  }

  async function disconnectEmail() {
    setBusy("gmail");
    setError("");
    try {
      await integrationsApi.disconnectEmail();
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Disconnect failed");
    } finally {
      setBusy("");
    }
  }

  async function connectTelegram(e: FormEvent) {
    e.preventDefault();
    setBusy("telegram");
    setError("");
    setNotice("");
    try {
      const res = (await integrationsApi.connectTelegram({
        chat_id: telegramChatId.trim(),
        username: telegramUsername.trim() || undefined,
        bot_token: telegramBotToken.trim() || undefined,
      })) as { bot_configured?: boolean };
      setTelegramBotToken("");
      setNotice(
        res?.bot_configured || data?.telegram?.bot_configured || healthOk(health?.telegram_bot)
          ? "Telegram connected. A confirmation message was sent to your chat."
          : "Telegram connected. Add a bot token to enable live alerts."
      );
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Telegram connect failed");
    } finally {
      setBusy("");
    }
  }

  async function detectTelegramChat() {
    setBusy("telegram-detect");
    setError("");
    setNotice("");
    try {
      const res = await integrationsApi.detectTelegram({
        bot_token: telegramBotToken.trim() || undefined,
      });
      if (res.bot_username) setDetectedBot(res.bot_username);
      const chat = res.chats.find((c) => c.type === "private") || res.chats[0];
      if (!chat) {
        setError(
          `No chats found. Open t.me/${res.bot_username || "your_bot"} in Telegram, press Start, then click Detect again.`
        );
        return;
      }
      setTelegramChatId(chat.chat_id);
      if (chat.username) setTelegramUsername(chat.username);
      setNotice(`Found chat ${chat.name || chat.username || chat.chat_id}. Click Connect Telegram.`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not detect chat");
    } finally {
      setBusy("");
    }
  }

  async function disconnectTelegram() {
    setBusy("telegram");
    setError("");
    setNotice("");
    try {
      await integrationsApi.disconnectTelegram();
      setTelegramChatId("");
      setTelegramUsername("");
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Disconnect failed");
    } finally {
      setBusy("");
    }
  }

  async function testTelegram() {
    setBusy("telegram-test");
    setError("");
    setNotice("");
    try {
      await integrationsApi.testTelegram();
      setNotice("Test notification sent to Telegram.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Test notification failed");
    } finally {
      setBusy("");
    }
  }

  const email = data?.email || {};
  const telegram = data?.telegram || {};
  const adzuna = data?.adzuna || {};
  const adzunaJobs = adzuna.active_jobs ?? 0;
  const adzunaCountry = (adzuna.country || "gb").toUpperCase() === "GB" ? "UK" : (adzuna.country || "").toUpperCase();
  const botConfigured = !!(telegram.bot_configured || healthOk(health?.telegram_bot));
  const botUsername = telegram.bot_username || "";

  const healthEntries = useMemo(() => {
    return Object.entries(health || {}).map(([key, value]) => {
      const meta = HEALTH_META[key] || {
        label: key,
        hint: "Service dependency",
        icon: Server,
      };
      return { key, value, ...meta, ok: healthOk(value) };
    });
  }, [health]);

  const healthScore = useMemo(() => {
    if (!healthEntries.length) return 0;
    const ok = healthEntries.filter((h) => h.ok).length;
    return Math.round((ok / healthEntries.length) * 100);
  }, [healthEntries]);

  return (
    <AppShell>
      <div className="relative">

        <div className="relative space-y-6">
          <div className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
            <div className="max-w-2xl">
              <h1 className="text-[26px] font-semibold leading-tight tracking-[-0.02em] text-slate-900">
                Integrations
              </h1>
              <p className="mt-1 max-w-xl text-[14px] leading-relaxed text-slate-500">
                Connect Gmail, Telegram alerts, and Adzuna job discovery. API keys
                stay server-side — never in the browser.
              </p>
            </div>

            <div className="flex items-center gap-2 self-start lg:self-auto">
              <Link
                href="/responses"
                className="inline-flex h-10 items-center gap-2 rounded-xl border border-line bg-white px-3.5 text-[13px] font-semibold text-slate-900 shadow-tile transition hover:bg-[#f8f9fb]"
              >
                <Mail className="h-3.5 w-3.5 text-ink-muted" />
                Responses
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
                label: "Gmail",
                value: email.connected ? "Connected" : "Offline",
                hint: email.connected
                  ? email.email_address || "OAuth active"
                  : "Connect to monitor inbox",
              },
              {
                label: "Telegram",
                value: telegram.connected ? "Connected" : "Offline",
                hint: telegram.connected
                  ? telegram.username
                    ? `@${telegram.username}`
                    : `Chat ${telegram.chat_id}`
                  : "Push interview & review alerts",
              },
              {
                label: "Adzuna",
                value: adzuna.configured ? "Connected" : "Not set up",
                hint: `${adzunaJobs} active ${adzunaCountry} job${adzunaJobs === 1 ? "" : "s"}`,
              },
              {
                label: "Health score",
                value: `${healthScore}%`,
                hint: `${healthEntries.filter((h) => h.ok).length}/${healthEntries.length || 0} services ready`,
              },
            ].map((s) => (
              <div
                key={s.label}
                className={cn(
                  "relative overflow-hidden rounded-2xl border border-line bg-white p-4 shadow-tile"
                )}
              >
                <p className="text-[12px] font-medium text-ink-muted">{s.label}</p>
                <p className="mt-2 text-[1.65rem] font-semibold tracking-tight text-slate-900">
                  {s.value}
                </p>
                <p className="mt-1 truncate text-[12px] text-ink-muted">{s.hint}</p>
              </div>
            ))}
          </div>

          <ErrorBanner message={error} />
          {notice && (
            <div className="flex items-center gap-2 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-[13px] font-medium text-emerald-700">
              <Check className="h-4 w-4" strokeWidth={2.5} />
              {notice}
            </div>
          )}

          <div className="rounded-2xl border border-[#dbe6fe] bg-[#f5f8ff] px-4 py-3.5 sm:px-5">
            <div className="flex items-start gap-3">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white text-[#2557e6] shadow-sm ring-1 ring-[#dbe6fe]">
                <ShieldCheck className="h-4 w-4" />
              </div>
              <div>
                <p className="text-[13px] font-semibold text-slate-900">
                  Credentials never leave the server
                </p>
                <p className="mt-0.5 text-[13px] leading-relaxed text-ink-secondary">
                  Gmail uses read-only OAuth. Telegram bot tokens are encrypted and only
                  used for outbound alerts. The Adzuna API key is only read by the server.
                </p>
              </div>
            </div>
          </div>

          {loading && !data ? (
            <div className="flex h-72 flex-col items-center justify-center gap-3 rounded-2xl border border-line bg-white text-[14px] text-ink-muted shadow-tile">
              <Loader2 className="h-5 w-5 animate-spin" />
              Loading integrations…
            </div>
          ) : (
            <div className="grid gap-4 lg:grid-cols-2">
              {/* Gmail */}
              <section className="overflow-hidden rounded-2xl border border-line bg-white shadow-tile">
                <div className="border-b border-[#eef0f3] px-5 py-4">
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-start gap-3">
                      <div
                        className={cn(
                          "flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl",
                          email.connected
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-[#f4f6f8] text-slate-900"
                        )}
                      >
                        <Mail className="h-5 w-5" />
                      </div>
                      <div>
                        <h2 className="text-[15px] font-semibold text-slate-900">Gmail</h2>
                        <p className="mt-0.5 text-[13px] text-ink-secondary">
                          Inbox monitoring for confirmations & invites
                        </p>
                      </div>
                    </div>
                    <span
                      className={cn(
                        "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[11px] font-semibold",
                        email.connected
                          ? "bg-emerald-50 text-emerald-700"
                          : "bg-[#f4f6f8] text-ink-secondary"
                      )}
                    >
                      <span
                        className={cn(
                          "h-1.5 w-1.5 rounded-full",
                          email.connected ? "bg-emerald-600" : "bg-ink-muted"
                        )}
                      />
                      {email.connected ? "Connected" : "Not connected"}
                    </span>
                  </div>
                </div>

                <div className="space-y-5 px-5 py-5">
                  <p className="text-[13px] leading-relaxed text-ink-secondary">
                    Read-only OAuth access to classify application-related emails.
                    CareerOS never sends employer replies without your explicit
                    authorisation.
                  </p>

                  {email.connected && email.email_address && (
                    <div className="rounded-xl border border-[#e8eaee] bg-[#fafbfc] px-4 py-3">
                      <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                        Connected account
                      </p>
                      <p className="mt-1.5 text-[14px] font-medium text-slate-900">
                        {email.email_address}
                      </p>
                    </div>
                  )}

                  {!email.connected && !healthOk(health?.google_oauth) && (
                    <div className="rounded-xl border border-[#f5d9a8] bg-[#fff8eb] px-4 py-3 text-[13px] leading-relaxed text-[#92400e]">
                      Google OAuth is not configured on the server. Add{" "}
                      <code className="rounded bg-white/70 px-1 text-[12px]">
                        GOOGLE_CLIENT_ID
                      </code>{" "}
                      and secret before connecting Gmail.
                    </div>
                  )}

                  <div className="flex flex-wrap gap-2">
                    {email.connected ? (
                      <button
                        type="button"
                        onClick={disconnectEmail}
                        disabled={!!busy}
                        className="inline-flex h-11 items-center gap-2 rounded-xl border border-line bg-white px-4 text-[13px] font-semibold text-slate-900 transition hover:bg-[#f8f9fb] disabled:opacity-50"
                      >
                        {busy === "gmail" ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Unplug className="h-3.5 w-3.5" />
                        )}
                        Disconnect
                      </button>
                    ) : (
                      <button
                        type="button"
                        onClick={connectEmail}
                        disabled={!!busy || !healthOk(health?.google_oauth)}
                        className="inline-flex h-11 items-center gap-2 rounded-xl bg-[#2557e6] px-4 text-[13px] font-semibold text-white transition hover:bg-[#1d46cc] disabled:opacity-50"
                      >
                        {busy === "gmail" ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Link2 className="h-3.5 w-3.5" />
                        )}
                        Connect Gmail
                      </button>
                    )}
                    <Link
                      href="/responses"
                      className="inline-flex h-11 items-center gap-2 rounded-xl px-3 text-[13px] font-semibold text-ink-secondary transition hover:text-slate-900"
                    >
                      View employer responses
                    </Link>
                  </div>
                </div>
              </section>

              {/* Telegram */}
              <section className="overflow-hidden rounded-2xl border border-line bg-white shadow-tile">
                <div className="border-b border-[#eef0f3] px-5 py-4">
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-start gap-3">
                      <div
                        className={cn(
                          "flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl",
                          telegram.connected
                            ? "bg-[#e8f6fc] text-[#229ED9]"
                            : "bg-[#f4f6f8] text-slate-900"
                        )}
                      >
                        <MessageCircle className="h-5 w-5" />
                      </div>
                      <div>
                        <h2 className="text-[15px] font-semibold text-slate-900">
                          Telegram
                        </h2>
                        <p className="mt-0.5 text-[13px] text-ink-secondary">
                          Instant alerts for interviews & review queue
                        </p>
                      </div>
                    </div>
                    <span
                      className={cn(
                        "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[11px] font-semibold",
                        telegram.connected
                          ? "bg-[#e8f6fc] text-[#0b6e99]"
                          : "bg-[#f4f6f8] text-ink-secondary"
                      )}
                    >
                      <span
                        className={cn(
                          "h-1.5 w-1.5 rounded-full",
                          telegram.connected ? "bg-[#229ED9]" : "bg-ink-muted"
                        )}
                      />
                      {telegram.connected ? "Connected" : "Not connected"}
                    </span>
                  </div>
                </div>

                <div className="space-y-5 px-5 py-5">
                  <p className="text-[13px] leading-relaxed text-ink-secondary">
                    Receive push notifications when employers reply, applications need
                    approval, or Autopilot hits a credential blocker.
                  </p>

                  <ol className="space-y-2 rounded-xl border border-[#e8eaee] bg-[#fafbfc] px-4 py-3 text-[13px] text-ink-secondary">
                    <li>
                      1. Open{" "}
                      {botUsername ? (
                        <a
                          href={`https://t.me/${botUsername}`}
                          target="_blank"
                          rel="noreferrer"
                          className="font-semibold text-[#2557e6] hover:underline"
                        >
                          @{botUsername}
                        </a>
                      ) : (
                        <span className="font-medium text-slate-900">your CareerOS bot</span>
                      )}{" "}
                      and tap <span className="font-medium text-slate-900">Start</span>
                    </li>
                    <li>
                      2. Get your chat ID via{" "}
                      <a
                        href="https://t.me/userinfobot"
                        target="_blank"
                        rel="noreferrer"
                        className="font-semibold text-[#2557e6] hover:underline"
                      >
                        @userinfobot
                      </a>
                    </li>
                    <li>3. Paste the chat ID below and connect</li>
                  </ol>

                  {!botConfigured && (
                    <div className="rounded-xl border border-[#f5d9a8] bg-[#fff8eb] px-4 py-3 text-[13px] leading-relaxed text-[#92400e]">
                      Telegram bot token is not configured. Add{" "}
                      <code className="rounded bg-white/70 px-1 text-[12px]">
                        TELEGRAM_BOT_TOKEN
                      </code>{" "}
                      (and optional{" "}
                      <code className="rounded bg-white/70 px-1 text-[12px]">
                        TELEGRAM_BOT_USERNAME
                      </code>
                      ) to enable live messages.
                    </div>
                  )}

                  {telegram.connected ? (
                    <div className="space-y-4">
                      <div className="rounded-xl border border-[#e8eaee] bg-[#fafbfc] px-4 py-3">
                        <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                          Destination
                        </p>
                        <p className="mt-1.5 text-[14px] font-medium text-slate-900">
                          {telegram.username
                            ? `@${telegram.username}`
                            : `Chat ID ${telegram.chat_id}`}
                        </p>
                        {telegram.username && telegram.chat_id && (
                          <p className="mt-1 font-mono text-[12px] text-ink-muted">
                            {telegram.chat_id}
                          </p>
                        )}
                      </div>
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          onClick={testTelegram}
                          disabled={!!busy || !botConfigured}
                          className="inline-flex h-11 items-center gap-2 rounded-xl bg-[#2557e6] px-4 text-[13px] font-semibold text-white transition hover:bg-[#1d46cc] disabled:opacity-50"
                        >
                          {busy === "telegram-test" ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          ) : (
                            <Send className="h-3.5 w-3.5" />
                          )}
                          Send test
                        </button>
                        <button
                          type="button"
                          onClick={disconnectTelegram}
                          disabled={!!busy}
                          className="inline-flex h-11 items-center gap-2 rounded-xl border border-line bg-white px-4 text-[13px] font-semibold text-slate-900 transition hover:bg-[#f8f9fb] disabled:opacity-50"
                        >
                          {busy === "telegram" ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          ) : (
                            <Unplug className="h-3.5 w-3.5" />
                          )}
                          Disconnect
                        </button>
                      </div>
                    </div>
                  ) : (
                    <form onSubmit={connectTelegram} className="space-y-3">
                      <div>
                        <label className="mb-1.5 block text-[13px] font-medium text-slate-900">
                          Bot Token{" "}
                          <span className="font-normal text-ink-muted">
                            {botConfigured ? "(already configured — optional)" : "(from @BotFather)"}
                          </span>
                        </label>
                        <input
                          type="password"
                          value={telegramBotToken}
                          onChange={(e) => setTelegramBotToken(e.target.value)}
                          placeholder="123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11"
                          required={!botConfigured}
                          autoComplete="off"
                          className="h-11 w-full rounded-xl border border-line bg-[#fafbfc] px-3.5 font-mono text-[13px] text-slate-900 placeholder:text-ink-muted focus:border-[#2557e6]/40 focus:bg-white focus:outline-none"
                        />
                      </div>
                      <p className="rounded-xl bg-[#f4f6f8] px-3.5 py-2.5 text-[12px] leading-relaxed text-ink-secondary">
                        Open{" "}
                        {detectedBot || botUsername ? (
                          <a
                            href={`https://t.me/${detectedBot || botUsername}`}
                            target="_blank"
                            rel="noreferrer"
                            className="font-semibold text-[#2557e6] underline"
                          >
                            @{detectedBot || botUsername}
                          </a>
                        ) : (
                          "your bot"
                        )}{" "}
                        in Telegram and press <strong>Start</strong>, then click{" "}
                        <strong>Detect</strong> to fill your Chat ID.
                      </p>
                      <div>
                        <label className="mb-1.5 block text-[13px] font-medium text-slate-900">
                          Chat ID
                        </label>
                        <div className="flex gap-2">
                          <input
                            value={telegramChatId}
                            onChange={(e) => setTelegramChatId(e.target.value)}
                            placeholder="Press Start in your bot, then Detect"
                            required
                            className="h-11 w-full rounded-xl border border-line bg-[#fafbfc] px-3.5 text-[14px] text-slate-900 placeholder:text-ink-muted focus:border-[#2557e6]/40 focus:bg-white focus:outline-none"
                          />
                          <button
                            type="button"
                            onClick={detectTelegramChat}
                            disabled={!!busy || (!telegramBotToken.trim() && !botConfigured)}
                            className="inline-flex h-11 shrink-0 items-center gap-2 rounded-xl border border-line bg-white px-4 text-[13px] font-semibold text-slate-900 transition hover:bg-[#f8f9fb] disabled:opacity-50"
                          >
                            {busy === "telegram-detect" && (
                              <Loader2 className="h-3.5 w-3.5 animate-spin" />
                            )}
                            Detect
                          </button>
                        </div>
                      </div>
                      <div>
                        <label className="mb-1.5 block text-[13px] font-medium text-slate-900">
                          Username{" "}
                          <span className="font-normal text-ink-muted">(optional)</span>
                        </label>
                        <input
                          value={telegramUsername}
                          onChange={(e) => setTelegramUsername(e.target.value)}
                          placeholder="@username"
                          className="h-11 w-full rounded-xl border border-line bg-[#fafbfc] px-3.5 text-[14px] text-slate-900 placeholder:text-ink-muted focus:border-[#2557e6]/40 focus:bg-white focus:outline-none"
                        />
                      </div>
                      <button
                        type="submit"
                        disabled={!!busy || !telegramChatId.trim()}
                        className="inline-flex h-11 items-center gap-2 rounded-xl bg-[#2557e6] px-4 text-[13px] font-semibold text-white transition hover:bg-[#1d46cc] disabled:opacity-50"
                      >
                        {busy === "telegram" ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <MessageCircle className="h-3.5 w-3.5" />
                        )}
                        Connect Telegram
                      </button>
                    </form>
                  )}
                </div>
              </section>

              {/* Adzuna */}
              <section className="overflow-hidden rounded-2xl border border-line bg-white shadow-tile lg:col-span-2">
                <div className="border-b border-[#eef0f3] px-5 py-4">
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-start gap-3">
                      <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-[#eff4ff] text-[#2557e6]">
                        <Search className="h-5 w-5" />
                      </div>
                      <div>
                        <h2 className="text-[15px] font-semibold text-slate-900">Adzuna</h2>
                        <p className="mt-0.5 text-[13px] text-ink-secondary">
                          Job discovery source · {adzunaCountry || "UK"}
                        </p>
                      </div>
                    </div>
                    <span
                      className={cn(
                        "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[11px] font-semibold",
                        adzuna.configured
                          ? "bg-emerald-50 text-emerald-700"
                          : "bg-[#f4f6f8] text-ink-secondary"
                      )}
                    >
                      <span
                        className={cn(
                          "h-1.5 w-1.5 rounded-full",
                          adzuna.configured ? "bg-emerald-600" : "bg-ink-muted"
                        )}
                      />
                      {adzuna.configured ? "Connected" : "Not set up"}
                    </span>
                  </div>
                </div>

                <div className="space-y-5 px-5 py-5">
                  <p className="text-[13px] leading-relaxed text-ink-secondary">
                    Autopilot searches Adzuna every hour using the job titles, location and
                    minimum salary in your job preferences. Each job title uses one Adzuna API
                    call per run.
                  </p>

                  <div className="grid gap-3 sm:grid-cols-2">
                    <div className="rounded-xl border border-[#e8eaee] bg-[#fafbfc] px-4 py-3.5">
                      <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                        Active jobs
                      </p>
                      <p className="mt-2 text-[1.75rem] font-semibold tabular-nums text-slate-900">
                        {adzunaJobs}
                      </p>
                    </div>
                    <div className="rounded-xl border border-[#e8eaee] bg-[#fafbfc] px-4 py-3.5">
                      <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                        Search country
                      </p>
                      <p className="mt-2 text-[1.75rem] font-semibold text-slate-900">
                        {adzunaCountry || "—"}
                      </p>
                    </div>
                  </div>

                  {!adzuna.configured && (
                    <p className="rounded-xl bg-amber-50 px-4 py-3 text-[13px] text-amber-800">
                      Add <code className="font-mono">ADZUNA_APP_ID</code> and{" "}
                      <code className="font-mono">ADZUNA_APP_KEY</code> to the server{" "}
                      <code className="font-mono">.env</code> to enable discovery.
                    </p>
                  )}

                  <div className="flex flex-wrap gap-2">
                    <Link
                      href="/discover"
                      className="inline-flex h-9 items-center rounded-xl border border-line bg-white px-3 text-[12px] font-semibold text-slate-900"
                    >
                      Open Discover Jobs
                    </Link>
                    <Link
                      href="/preferences"
                      className="inline-flex h-9 items-center px-2 text-[12px] font-semibold text-ink-secondary hover:text-slate-900"
                    >
                      Edit search job titles
                    </Link>
                  </div>
                </div>
              </section>

              {/* Health */}
              <section className="overflow-hidden rounded-2xl border border-line bg-white shadow-tile lg:col-span-2">
                <div className="flex flex-wrap items-end justify-between gap-3 border-b border-[#eef0f3] px-5 py-4">
                  <div>
                    <h2 className="text-[15px] font-semibold text-slate-900">
                      Integration health
                    </h2>
                    <p className="mt-0.5 text-[13px] text-ink-secondary">
                      Runtime dependencies required for Autopilot to operate
                    </p>
                  </div>
                  <div className="text-right">
                    <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                      Overall
                    </p>
                    <p className="text-[1.5rem] font-semibold tabular-nums text-slate-900">
                      {healthScore}%
                    </p>
                  </div>
                </div>

                <div className="px-5 py-5">
                  <div className="mb-5 h-1.5 overflow-hidden rounded-full bg-[#eef0f3]">
                    <div
                      className="h-full rounded-full bg-[#2557e6] transition-all"
                      style={{ width: `${healthScore}%` }}
                    />
                  </div>

                  {!healthEntries.length ? (
                    <p className="py-8 text-center text-[13px] text-ink-muted">
                      No health signals returned.
                    </p>
                  ) : (
                    <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                      {healthEntries.map((item) => {
                        const Icon = item.icon;
                        return (
                          <li
                            key={item.key}
                            className={cn(
                              "rounded-xl border px-4 py-3.5",
                              item.ok
                                ? "border-[#dbe6fe] bg-[#f5f8ff]"
                                : "border-[#e8eaee] bg-[#fafbfc]"
                            )}
                          >
                            <div className="flex items-start justify-between gap-3">
                              <div className="flex items-start gap-3">
                                <div
                                  className={cn(
                                    "flex h-9 w-9 shrink-0 items-center justify-center rounded-xl",
                                    item.ok
                                      ? "bg-white text-[#2557e6] shadow-sm ring-1 ring-[#dbe6fe]"
                                      : "bg-[#f0f2f5] text-ink-muted"
                                  )}
                                >
                                  <Icon className="h-4 w-4" />
                                </div>
                                <div>
                                  <p className="text-[13px] font-semibold text-slate-900">
                                    {item.label}
                                  </p>
                                  <p className="mt-0.5 text-[12px] text-ink-muted">
                                    {item.hint}
                                  </p>
                                  {typeof item.value === "string" && item.ok && (
                                    <p className="mt-2 truncate font-mono text-[11px] text-ink-muted">
                                      {item.value}
                                    </p>
                                  )}
                                </div>
                              </div>
                              <span
                                className={cn(
                                  "inline-flex h-6 w-6 items-center justify-center rounded-full",
                                  item.ok
                                    ? "bg-emerald-600 text-white"
                                    : "bg-[#e8eaee] text-ink-muted"
                                )}
                              >
                                {item.ok ? (
                                  <Check className="h-3.5 w-3.5" strokeWidth={3} />
                                ) : (
                                  <X className="h-3.5 w-3.5" strokeWidth={3} />
                                )}
                              </span>
                            </div>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </div>
              </section>
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
