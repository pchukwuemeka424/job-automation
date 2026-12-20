"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import {
  Background,
  BackgroundVariant,
  Controls,
  Handle,
  MarkerType,
  MiniMap,
  Position,
  ReactFlow,
  addEdge,
  useEdgesState,
  useNodesState,
  type Connection,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  Clock,
  FileText,
  ListChecks,
  Loader2,
  Mail,
  MessageCircle,
  Play,
  RotateCcw,
  Save,
  Search,
  Send,
  Target,
  X,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ErrorBanner } from "@/components/ui";
import { pipelineApi } from "@/lib/api";
import { useLiveRefresh } from "@/lib/useLiveRefresh";
import { cn } from "@/lib/utils";

type ConfigField = {
  key: string;
  label: string;
  type: "number" | "boolean";
  min?: number;
  max?: number;
  step?: number;
  default: number | boolean;
};

type CatalogEntry = {
  type: string;
  label: string;
  agent: string;
  description: string;
  output_label: string;
  config_fields: ConfigField[];
  allowed_targets: string[];
  default_position: { x: number; y: number };
};

type WorkflowNodeDto = {
  id: string;
  type: string;
  enabled: boolean;
  position: { x: number; y: number };
  config: Record<string, number | boolean>;
};

type WorkflowDto = {
  nodes: WorkflowNodeDto[];
  edges: { source: string; target: string }[];
  active: string[];
  catalog: CatalogEntry[];
  updated_at: string;
};

type NodeRuntime = {
  status: "idle" | "running" | "completed" | "failed";
  error: string;
  run_id: string | null;
  last_output: Record<string, unknown>;
  last_run_at: string | null;
  count_24h: number;
  message: string;
};

type RuntimeDto = {
  run_id: string | null;
  running: boolean;
  nodes: Record<string, NodeRuntime>;
  active_edges: string[];
  autopilot: {
    status: string;
    mode: string;
    applications_today: number;
    daily_cap: number;
    emergency_stop: boolean;
  };
};

type TaskDto = {
  id: string;
  run_id: string | null;
  status: string;
  task_type: string;
  output: Record<string, unknown>;
  error: string;
  started_at: string | null;
  completed_at: string | null;
  duration_seconds: number | null;
};

type AgentNodeData = {
  nodeType: string;
  enabled: boolean;
  config: Record<string, number | boolean>;
};

type AgentFlowNode = Node<AgentNodeData, "agent">;

const ROOT_TYPES = ["trigger", "response_monitor"];

const NODE_STYLE: Record<
  string,
  { icon: React.ComponentType<{ className?: string; strokeWidth?: number }>; tint: string }
> = {
  trigger: { icon: Clock, tint: "bg-slate-100 text-slate-700" },
  job_hunter: { icon: Search, tint: "bg-brand-50 text-brand-700" },
  job_matching: { icon: Target, tint: "bg-plum-50 text-plum-600" },
  cv_tailoring: { icon: FileText, tint: "bg-amber-50 text-amber-700" },
  application_answers: { icon: ListChecks, tint: "bg-forest-50 text-forest-600" },
  submission: { icon: Send, tint: "bg-brand-50 text-brand-600" },
  telegram_notifier: { icon: MessageCircle, tint: "bg-sky-50 text-sky-700" },
  response_monitor: { icon: Mail, tint: "bg-rose-50 text-rose-700" },
};

const STATUS_STYLE: Record<NodeRuntime["status"], { dot: string; label: string }> = {
  idle: { dot: "bg-slate-300", label: "Idle" },
  running: { dot: "bg-brand-500 animate-pulse", label: "Running" },
  completed: { dot: "bg-emerald-500", label: "Completed" },
  failed: { dot: "bg-rose-500", label: "Failed" },
};

const MODE_LABEL: Record<string, string> = {
  full_autopilot: "Full Autopilot",
  hybrid: "Hybrid",
  approval: "Approval",
};

type PipelineContextValue = {
  runtime: RuntimeDto | null;
  catalog: Record<string, CatalogEntry>;
  active: Set<string>;
  onToggle: (id: string) => void;
};

const PipelineContext = createContext<PipelineContextValue>({
  runtime: null,
  catalog: {},
  active: new Set(),
  onToggle: () => {},
});

function timeAgo(value: string | null) {
  if (!value) return "never";
  const secs = Math.round((Date.now() - new Date(value).getTime()) / 1000);
  if (secs < 60) return "just now";
  const mins = Math.round(secs / 60);
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.round(hours / 24)}d ago`;
}

function computeActive(nodes: AgentFlowNode[], edges: Edge[]): Set<string> {
  const enabled = new Set(nodes.filter((n) => n.data.enabled).map((n) => n.id));
  const children = new Map<string, string[]>();
  for (const e of edges) {
    children.set(e.source, [...(children.get(e.source) || []), e.target]);
  }
  const reachable = new Set<string>();
  const stack = ROOT_TYPES.filter((r) => enabled.has(r));
  while (stack.length) {
    const id = stack.pop() as string;
    if (reachable.has(id)) continue;
    reachable.add(id);
    for (const c of children.get(id) || []) if (enabled.has(c)) stack.push(c);
  }
  return reachable;
}

function toFlowNodes(dto: WorkflowDto): AgentFlowNode[] {
  return dto.nodes.map((n) => ({
    id: n.id,
    type: "agent",
    position: n.position,
    deletable: false,
    data: { nodeType: n.type, enabled: n.enabled, config: n.config },
  }));
}

function toFlowEdges(dto: WorkflowDto): Edge[] {
  return dto.edges.map((e) => ({
    id: `${e.source}->${e.target}`,
    source: e.source,
    target: e.target,
  }));
}

function AgentNode({ id, data, selected }: NodeProps<AgentFlowNode>) {
  const { runtime, catalog, active, onToggle } = useContext(PipelineContext);
  const meta = catalog[data.nodeType];
  const style = NODE_STYLE[data.nodeType] || NODE_STYLE.trigger;
  const Icon = style.icon;
  const rt = runtime?.nodes[id];
  const status = STATUS_STYLE[rt?.status || "idle"];
  const isRoot = ROOT_TYPES.includes(data.nodeType);
  const isSink = (meta?.allowed_targets || []).length === 0;
  const disconnected = data.enabled && !active.has(id);

  return (
    <div
      className={cn(
        "w-[228px] rounded-2xl border bg-white shadow-card transition",
        selected ? "border-brand-500 ring-4 ring-brand-100" : "border-line",
        !data.enabled && "border-dashed opacity-60",
        rt?.status === "running" && "shadow-[0_0_0_4px_rgba(37,87,230,0.12)]"
      )}
    >
      {!isRoot && (
        <Handle
          type="target"
          position={Position.Left}
          className="!h-3 !w-3 !border-2 !border-white !bg-slate-400"
        />
      )}
      <div className="flex items-start gap-3 p-3.5">
        <div className={cn("flex h-10 w-10 shrink-0 items-center justify-center rounded-xl", style.tint)}>
          <Icon className="h-[18px] w-[18px]" strokeWidth={1.9} />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-center justify-between gap-2">
            <p className="truncate text-[13px] font-semibold text-slate-900">{meta?.label || id}</p>
            <span className={cn("h-2.5 w-2.5 shrink-0 rounded-full", status.dot)} title={status.label} />
          </div>
          <p className="mt-0.5 text-[11px] text-ink-muted">
            {!data.enabled
              ? "Disabled"
              : disconnected
                ? "Not connected to a trigger"
                : rt?.status === "failed"
                  ? "Last run failed"
                  : status.label}
          </p>
        </div>
      </div>
      <div className="flex items-center justify-between border-t border-line px-3.5 py-2.5">
        <div className="text-[11px] text-ink-secondary">
          <span className="font-semibold text-slate-900">{rt?.count_24h ?? 0}</span>{" "}
          {meta?.output_label || "items"} · 24h
        </div>
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            onToggle(id);
          }}
          className={cn(
            "nodrag relative h-5 w-9 rounded-full transition",
            data.enabled ? "bg-brand-600" : "bg-slate-300"
          )}
          aria-label={data.enabled ? "Disable node" : "Enable node"}
        >
          <span
            className={cn(
              "absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition",
              data.enabled ? "left-[18px]" : "left-0.5"
            )}
          />
        </button>
      </div>
      {!isSink && (
        <Handle
          type="source"
          position={Position.Right}
          className="!h-3 !w-3 !border-2 !border-white !bg-brand-600"
        />
      )}
    </div>
  );
}

const nodeTypes = { agent: AgentNode };

function formatOutput(output: Record<string, unknown>) {
  return Object.entries(output || {}).filter(
    ([, v]) => typeof v === "number" || typeof v === "string" || typeof v === "boolean"
  );
}

function Inspector({
  node,
  meta,
  runtime,
  tasks,
  onClose,
  onToggle,
  onConfig,
}: {
  node: AgentFlowNode;
  meta: CatalogEntry;
  runtime?: NodeRuntime;
  tasks: TaskDto[];
  onClose: () => void;
  onToggle: () => void;
  onConfig: (key: string, value: number | boolean) => void;
}) {
  const style = NODE_STYLE[node.data.nodeType] || NODE_STYLE.trigger;
  const Icon = style.icon;
  const status = STATUS_STYLE[runtime?.status || "idle"];

  return (
    <aside className="flex w-full flex-col overflow-hidden rounded-2xl border border-line bg-white shadow-card lg:w-[340px]">
      <div className="flex items-start gap-3 border-b border-line p-4">
        <div className={cn("flex h-10 w-10 items-center justify-center rounded-xl", style.tint)}>
          <Icon className="h-[18px] w-[18px]" strokeWidth={1.9} />
        </div>
        <div className="min-w-0 flex-1">
          <p className="text-[14px] font-semibold text-slate-900">{meta.label}</p>
          <p className="mt-0.5 flex items-center gap-1.5 text-[12px] text-ink-secondary">
            <span className={cn("h-2 w-2 rounded-full", status.dot)} />
            {status.label}
            {runtime?.last_run_at ? ` · ${timeAgo(runtime.last_run_at)}` : ""}
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="rounded-lg p-1 text-ink-muted hover:bg-slate-100 hover:text-slate-900"
          aria-label="Close"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="flex-1 space-y-5 overflow-y-auto p-4">
        <p className="text-[12.5px] leading-relaxed text-ink-secondary">{meta.description}</p>

        <label className="flex items-center justify-between rounded-xl border border-line bg-[#fafbfc] px-3.5 py-2.5 text-[13px] text-slate-900">
          Node enabled
          <input
            type="checkbox"
            checked={node.data.enabled}
            onChange={onToggle}
            className="h-4 w-4 rounded border-[#c5cbd4] text-brand-600"
          />
        </label>

        {meta.config_fields.length > 0 && (
          <div className="space-y-3">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-ink-muted">Settings</p>
            {meta.config_fields.map((f) =>
              f.type === "boolean" ? (
                <label
                  key={f.key}
                  className="flex items-center justify-between gap-3 text-[12.5px] text-slate-800"
                >
                  {f.label}
                  <input
                    type="checkbox"
                    checked={Boolean(node.data.config[f.key] ?? f.default)}
                    onChange={(e) => onConfig(f.key, e.target.checked)}
                    className="h-4 w-4 rounded border-[#c5cbd4] text-brand-600"
                  />
                </label>
              ) : (
                <label key={f.key} className="block text-[12.5px] text-slate-800">
                  {f.label}
                  <input
                    type="number"
                    min={f.min}
                    max={f.max}
                    step={f.step}
                    value={Number(node.data.config[f.key] ?? f.default)}
                    onChange={(e) => onConfig(f.key, Number(e.target.value))}
                    className="mt-1.5 h-10 w-full rounded-xl border border-line bg-[#fafbfc] px-3 text-[13px] text-slate-900 focus:border-brand-500/40 focus:bg-white focus:outline-none"
                  />
                </label>
              )
            )}
          </div>
        )}

        {runtime?.error && (
          <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-[12px] text-rose-700">
            {runtime.error}
          </div>
        )}

        {formatOutput(runtime?.last_output || {}).length > 0 && (
          <div>
            <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-ink-muted">
              Last output
            </p>
            <div className="grid grid-cols-2 gap-2">
              {formatOutput(runtime?.last_output || {}).map(([k, v]) => (
                <div key={k} className="rounded-xl bg-[#f6f7fa] px-3 py-2">
                  <p className="text-[10.5px] capitalize text-ink-muted">{k.replace(/_/g, " ")}</p>
                  <p className="truncate text-[13px] font-semibold text-slate-900">{String(v)}</p>
                </div>
              ))}
            </div>
          </div>
        )}

        <div>
          <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-ink-muted">
            Recent runs
          </p>
          {tasks.length === 0 ? (
            <p className="text-[12px] text-ink-muted">This node has not run yet.</p>
          ) : (
            <ul className="space-y-1.5">
              {tasks.map((t) => {
                const s = STATUS_STYLE[(t.status as NodeRuntime["status"]) || "idle"] || STATUS_STYLE.idle;
                const summary = formatOutput(t.output)
                  .slice(0, 2)
                  .map(([k, v]) => `${v} ${k.replace(/_/g, " ")}`)
                  .join(" · ");
                return (
                  <li key={t.id} className="rounded-xl border border-line px-3 py-2">
                    <div className="flex items-center justify-between text-[12px]">
                      <span className="flex items-center gap-1.5 font-medium text-slate-900">
                        <span className={cn("h-1.5 w-1.5 rounded-full", s.dot)} />
                        {timeAgo(t.started_at)}
                      </span>
                      <span className="text-ink-muted">
                        {t.duration_seconds != null ? `${t.duration_seconds}s` : t.status}
                      </span>
                    </div>
                    <p className="mt-0.5 truncate text-[11.5px] text-ink-secondary">
                      {t.error || summary || t.task_type.replace(/_/g, " ")}
                    </p>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>
    </aside>
  );
}

export default function PipelinePage() {
  const [workflow, setWorkflow] = useState<WorkflowDto | null>(null);
  const [runtime, setRuntime] = useState<RuntimeDto | null>(null);
  const [nodes, setNodes, onNodesChange] = useNodesState<AgentFlowNode>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const [dirty, setDirty] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [tasks, setTasks] = useState<TaskDto[]>([]);
  const [saving, setSaving] = useState(false);
  const [queueing, setQueueing] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const catalog = useMemo(() => {
    const map: Record<string, CatalogEntry> = {};
    for (const c of workflow?.catalog || []) map[c.type] = c;
    return map;
  }, [workflow]);

  const applyWorkflow = useCallback(
    (dto: WorkflowDto) => {
      setWorkflow(dto);
      setNodes(toFlowNodes(dto));
      setEdges(toFlowEdges(dto));
      setDirty(false);
    },
    [setNodes, setEdges]
  );

  useEffect(() => {
    Promise.all([pipelineApi.workflow(), pipelineApi.runtime()])
      .then(([wf, rt]) => {
        applyWorkflow(wf as WorkflowDto);
        setRuntime(rt as RuntimeDto);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load pipeline"));
  }, [applyWorkflow]);

  const selectedRuntime = selectedId ? runtime?.nodes[selectedId] : undefined;
  const selectedLastRun = selectedRuntime?.last_run_at;
  const selectedStatus = selectedRuntime?.status;

  useEffect(() => {
    if (!selectedId) {
      setTasks([]);
      return;
    }
    pipelineApi
      .nodeTasks(selectedId)
      .then((res) => setTasks((res as { tasks: TaskDto[] }).tasks))
      .catch(() => setTasks([]));
  }, [selectedId, selectedLastRun, selectedStatus]);

  useLiveRefresh(
    async () => {
      setRuntime((await pipelineApi.runtime()) as RuntimeDto);
    },
    { intervalMs: runtime?.running || queueing ? 2500 : 5000 }
  );

  const active = useMemo(() => computeActive(nodes, edges), [nodes, edges]);

  const updateNode = useCallback(
    (id: string, fn: (data: AgentNodeData) => AgentNodeData) => {
      setNodes((prev) => prev.map((n) => (n.id === id ? { ...n, data: fn(n.data) } : n)));
      setDirty(true);
    },
    [setNodes]
  );

  const onToggle = useCallback(
    (id: string) => updateNode(id, (d) => ({ ...d, enabled: !d.enabled })),
    [updateNode]
  );

  const isValidConnection = useCallback(
    (c: Connection | Edge) => {
      if (!c.source || !c.target || c.source === c.target) return false;
      const allowed = catalog[c.source]?.allowed_targets || [];
      if (!allowed.includes(c.target)) return false;
      return !edges.some((e) => e.source === c.source && e.target === c.target);
    },
    [catalog, edges]
  );

  const onConnect = useCallback(
    (c: Connection) => {
      setEdges((eds) => addEdge({ ...c, id: `${c.source}->${c.target}` }, eds));
      setDirty(true);
    },
    [setEdges]
  );

  const displayEdges = useMemo(() => {
    const activeEdges = new Set(runtime?.active_edges || []);
    return edges.map((e) => {
      const flowing = activeEdges.has(e.id);
      const live = active.has(e.source) && active.has(e.target);
      const message = runtime?.nodes[e.source]?.message;
      return {
        ...e,
        animated: flowing,
        label: flowing && message ? message : undefined,
        labelStyle: { fontSize: 11, fontWeight: 600, fill: "#1d46cc" },
        labelBgStyle: { fill: "#eff4ff" },
        labelBgPadding: [6, 3] as [number, number],
        labelBgBorderRadius: 6,
        style: {
          stroke: flowing ? "#2557e6" : live ? "#97a3b6" : "#d2d7e0",
          strokeWidth: flowing ? 2.25 : 1.5,
          strokeDasharray: live || flowing ? undefined : "4 4",
        },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color: flowing ? "#2557e6" : live ? "#97a3b6" : "#d2d7e0",
        },
      };
    });
  }, [edges, runtime, active]);

  async function save() {
    setSaving(true);
    setError("");
    try {
      const body = {
        nodes: nodes.map((n) => ({
          id: n.id,
          type: n.data.nodeType,
          enabled: n.data.enabled,
          position: { x: Math.round(n.position.x), y: Math.round(n.position.y) },
          config: n.data.config,
        })),
        edges: edges.map((e) => ({ source: e.source, target: e.target })),
      };
      applyWorkflow((await pipelineApi.saveWorkflow(body)) as WorkflowDto);
      setNotice("Workflow saved. The next run will follow it.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Save failed");
    } finally {
      setSaving(false);
    }
  }

  async function runNow() {
    setQueueing(true);
    setError("");
    try {
      if (dirty) await save();
      await pipelineApi.runNow();
      setNotice("Run queued. Watch the nodes light up as each agent hands off to the next.");
      setRuntime((await pipelineApi.runtime()) as RuntimeDto);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start a run");
    } finally {
      window.setTimeout(() => setQueueing(false), 6000);
    }
  }

  function resetLayout() {
    setNodes((prev) =>
      prev.map((n) => ({ ...n, position: catalog[n.data.nodeType]?.default_position || n.position }))
    );
    setDirty(true);
  }

  useEffect(() => {
    if (!notice) return;
    const t = window.setTimeout(() => setNotice(""), 5000);
    return () => window.clearTimeout(t);
  }, [notice]);

  const selectedNode = nodes.find((n) => n.id === selectedId);
  const ap = runtime?.autopilot;
  const apRunning = ap?.status === "running" && !ap?.emergency_stop;

  return (
    <AppShell>
      <div className="space-y-5">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div className="max-w-2xl">
            <h1 className="text-[26px] font-semibold leading-tight tracking-[-0.02em] text-slate-900">
              Pipeline
            </h1>
            <p className="mt-1.5 text-[14px] text-ink-secondary">
              See how your agents hand work to each other, and change the workflow they follow.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {ap && (
              <span
                className={cn(
                  "inline-flex h-10 items-center gap-2 rounded-xl border px-3 text-[12.5px] font-medium",
                  apRunning
                    ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                    : "border-line bg-white text-ink-secondary"
                )}
              >
                <span className={cn("h-2 w-2 rounded-full", apRunning ? "bg-emerald-500" : "bg-slate-400")} />
                {ap.emergency_stop ? "Emergency stop" : apRunning ? "Running" : "Paused"} ·{" "}
                {MODE_LABEL[ap.mode] || ap.mode} · {ap.applications_today}/{ap.daily_cap} today
              </span>
            )}
            {dirty && <span className="text-[12px] font-medium text-amber-600">Unsaved changes</span>}
            <button
              type="button"
              onClick={resetLayout}
              className="inline-flex h-10 items-center gap-2 rounded-xl border border-line bg-white px-3.5 text-[13px] font-medium text-slate-700 shadow-tile hover:text-slate-900"
            >
              <RotateCcw className="h-4 w-4" /> Reset layout
            </button>
            <button
              type="button"
              onClick={save}
              disabled={!dirty || saving}
              className="inline-flex h-10 items-center gap-2 rounded-xl border border-line bg-white px-3.5 text-[13px] font-medium text-slate-700 shadow-tile hover:text-slate-900 disabled:opacity-50"
            >
              {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
              Save workflow
            </button>
            <button
              type="button"
              onClick={runNow}
              disabled={queueing || runtime?.running}
              className="inline-flex h-10 items-center gap-2 rounded-xl bg-brand-600 px-4 text-[13px] font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
            >
              {queueing || runtime?.running ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Play className="h-4 w-4" />
              )}
              {runtime?.running ? "Running…" : "Run now"}
            </button>
          </div>
        </div>

        {error && <ErrorBanner message={error} />}
        {notice && (
          <div className="rounded-xl border border-brand-100 bg-brand-50 px-4 py-2.5 text-[13px] text-brand-800">
            {notice}
          </div>
        )}

        <div className="flex flex-col gap-4 lg:flex-row">
          <div className="h-[640px] min-w-0 flex-1 overflow-hidden rounded-2xl border border-line bg-white shadow-card">
            <PipelineContext.Provider value={{ runtime, catalog, active, onToggle }}>
              <ReactFlow
                nodes={nodes}
                edges={displayEdges}
                nodeTypes={nodeTypes}
                onNodesChange={(changes) => {
                  onNodesChange(changes);
                  if (changes.some((c) => c.type === "position" && c.dragging === false)) setDirty(true);
                }}
                onEdgesChange={(changes) => {
                  onEdgesChange(changes);
                  if (changes.some((c) => c.type === "remove")) setDirty(true);
                }}
                onConnect={onConnect}
                isValidConnection={isValidConnection}
                onNodeClick={(_, n) => setSelectedId(n.id)}
                onPaneClick={() => setSelectedId(null)}
                deleteKeyCode={["Backspace", "Delete"]}
                fitView
                fitViewOptions={{ padding: 0.15 }}
                minZoom={0.3}
                proOptions={{ hideAttribution: true }}
              >
                <Background variant={BackgroundVariant.Dots} gap={18} size={1.2} color="#d2d7e0" />
                <MiniMap
                  pannable
                  zoomable
                  className="!rounded-xl !border !border-line"
                  nodeColor={(n) => ((n.data as AgentNodeData).enabled ? "#bfd2fd" : "#e6e9ef")}
                />
                <Controls showInteractive={false} className="!rounded-xl !border !border-line !shadow-none" />
              </ReactFlow>
            </PipelineContext.Provider>
          </div>

          {selectedNode && catalog[selectedNode.data.nodeType] && (
            <Inspector
              node={selectedNode}
              meta={catalog[selectedNode.data.nodeType]}
              runtime={selectedRuntime}
              tasks={tasks}
              onClose={() => setSelectedId(null)}
              onToggle={() => onToggle(selectedNode.id)}
              onConfig={(key, value) =>
                updateNode(selectedNode.id, (d) => ({ ...d, config: { ...d.config, [key]: value } }))
              }
            />
          )}
        </div>

        <p className="text-[12px] text-ink-muted">
          Drag from the blue dot on a node to connect it to the next agent. Click a connection and press
          Delete to remove it. Disabled or unconnected agents are skipped on the next run.
        </p>
      </div>
    </AppShell>
  );
}
