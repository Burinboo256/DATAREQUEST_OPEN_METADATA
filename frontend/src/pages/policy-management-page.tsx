import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowDown,
  ArrowUp,
  Beaker,
  CopyPlus,
  FileDiff,
  GitBranch,
  Plus,
  RotateCcw,
  Save,
  Send,
  ShieldAlert,
  Trash2,
} from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { ApiError, apiRequest } from "@/lib/api-client";
import type {
  ApprovalPolicyStep,
  ApprovalType,
  PolicyCondition,
  PolicyField,
  PolicyOperator,
  PolicyPredicate,
  PolicySimulation,
  PolicyValue,
  PolicyVersion,
  PolicyVersionListResponse,
  RiskPolicyRule,
  WorkflowPolicyRule,
} from "@/types/api";

const fieldOptions: Array<{ value: PolicyField; label: string }> = [
  { value: "always", label: "ทุกคำร้อง" },
  { value: "contains_personal_data", label: "มีข้อมูลส่วนบุคคล" },
  { value: "external_sharing", label: "ส่งต่อภายนอก" },
  { value: "restricted_data", label: "ข้อมูล Restricted" },
  { value: "confidential_data", label: "ข้อมูล Confidential" },
  { value: "sensitive_tag", label: "มี Sensitive/PII tag" },
  { value: "missing_owner", label: "ไม่มี Data Owner" },
  { value: "missing_description", label: "ไม่มีคำอธิบาย" },
  { value: "quality_warning", label: "มีคำเตือนคุณภาพ" },
  { value: "cross_domain", label: "ข้าม Data Domain" },
  { value: "large_volume", label: "ข้อมูลปริมาณมาก" },
  { value: "direct_production_access", label: "เข้าถึง Production โดยตรง" },
  { value: "long_retention", label: "เก็บข้อมูลเกินหนึ่งปี" },
  { value: "identifier_columns", label: "มีคอลัมน์ระบุตัวบุคคล" },
  { value: "wildcard_columns", label: "ไม่ได้จำกัดคอลัมน์" },
  { value: "usage_type", label: "ประเภทการใช้งาน" },
  { value: "access_type", label: "รูปแบบการเข้าถึง" },
  { value: "retention_period_days", label: "จำนวนวันเก็บข้อมูล" },
  { value: "urgency", label: "ความเร่งด่วน" },
  { value: "estimated_volume", label: "ปริมาณข้อมูล" },
  { value: "department", label: "หน่วยงาน" },
  { value: "risk_level", label: "ระดับความเสี่ยง" },
  { value: "risk_score", label: "คะแนนความเสี่ยง" },
];

const booleanFields = new Set<PolicyField>([
  "always",
  "contains_personal_data",
  "external_sharing",
  "restricted_data",
  "confidential_data",
  "sensitive_tag",
  "missing_owner",
  "missing_description",
  "quality_warning",
  "cross_domain",
  "large_volume",
  "direct_production_access",
  "long_retention",
  "identifier_columns",
  "wildcard_columns",
]);
const numericFields = new Set<PolicyField>(["retention_period_days", "risk_score"]);
const approvalLabels: Record<ApprovalType, string> = {
  DATA_OWNER: "Data Owner",
  DATA_STEWARD: "Data Steward",
  SECURITY_REVIEWER: "Security Reviewer",
};

type PolicyTab = "risk" | "workflow" | "changes" | "simulate";

export function PolicyManagementPage() {
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [tab, setTab] = useState<PolicyTab>("risk");
  const [draft, setDraft] = useState<PolicyVersion | null>(null);
  const [requestId, setRequestId] = useState("");

  const versions = useQuery({
    queryKey: ["admin", "policies"],
    queryFn: () => apiRequest<PolicyVersionListResponse>("/admin/policies"),
  });
  useEffect(() => {
    if (!selectedId && versions.data?.items.length) {
      setSelectedId(versions.data.active_version_id ?? versions.data.items[0].id);
    }
  }, [selectedId, versions.data]);

  const detail = useQuery({
    queryKey: ["admin", "policies", selectedId],
    queryFn: () => apiRequest<PolicyVersion>(`/admin/policies/${selectedId}`),
    enabled: Boolean(selectedId),
  });
  useEffect(() => {
    setDraft(detail.data ? structuredClone(detail.data) : null);
  }, [detail.data]);
  const comparison = useQuery({
    queryKey: ["admin", "policies", draft?.based_on_id],
    queryFn: () => apiRequest<PolicyVersion>(`/admin/policies/${draft?.based_on_id}`),
    enabled: Boolean(draft?.based_on_id),
  });

  const dirty = useMemo(
    () => Boolean(draft && detail.data && JSON.stringify(draft) !== JSON.stringify(detail.data)),
    [draft, detail.data],
  );
  const editable = draft?.status === "DRAFT";

  const createDraft = useMutation({
    mutationFn: () => apiRequest<PolicyVersion>("/admin/policies", {
      method: "POST",
      body: JSON.stringify({
        title: `Policy draft from v${draft?.version ?? "default"}`,
        based_on_id: draft?.id ?? null,
      }),
    }),
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({ queryKey: ["admin", "policies"] });
      queryClient.setQueryData(["admin", "policies", created.id], created);
      setSelectedId(created.id);
      setDraft(created);
    },
  });
  const saveDraft = useMutation({
    mutationFn: () => apiRequest<PolicyVersion>(`/admin/policies/${draft?.id}`, {
      method: "PUT",
      body: JSON.stringify({
        lock_version: draft?.lock_version,
        title: draft?.title,
        description: draft?.description,
        risk_rules: draft?.risk_rules,
        workflow_rules: draft?.workflow_rules,
      }),
    }),
    onSuccess: async (saved) => {
      setDraft(saved);
      queryClient.setQueryData(["admin", "policies", saved.id], saved);
      await queryClient.invalidateQueries({ queryKey: ["admin", "policies"] });
    },
  });
  const publish = useMutation({
    mutationFn: () => apiRequest<PolicyVersion>(`/admin/policies/${draft?.id}/publish`, {
      method: "POST",
      body: JSON.stringify({ lock_version: draft?.lock_version }),
    }),
    onSuccess: async (published) => {
      setDraft(published);
      queryClient.setQueryData(["admin", "policies", published.id], published);
      await queryClient.invalidateQueries({ queryKey: ["admin", "policies"] });
    },
  });
  const rollback = useMutation({
    mutationFn: () => apiRequest<PolicyVersion>(`/admin/policies/${draft?.id}/rollback`, { method: "POST" }),
    onSuccess: async (published) => {
      await queryClient.invalidateQueries({ queryKey: ["admin", "policies"] });
      queryClient.setQueryData(["admin", "policies", published.id], published);
      setSelectedId(published.id);
      setDraft(published);
    },
  });
  const simulation = useMutation({
    mutationFn: () => apiRequest<PolicySimulation>(`/admin/policies/${draft?.id}/simulate`, {
      method: "POST",
      body: JSON.stringify({ request_id: requestId.trim() }),
    }),
  });

  const mutationError = createDraft.error ?? saveDraft.error ?? publish.error ?? rollback.error;

  if (versions.isPending) return <PageMessage>กำลังโหลด Policy Management</PageMessage>;
  if (versions.isError) return <PageMessage error>ไม่สามารถโหลด policy versions ได้</PageMessage>;

  return (
    <div className="space-y-6">
      <header className="border-b border-slate-200 pb-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 text-blue-700">
              <GitBranch className="h-5 w-5" aria-hidden="true" />
              <span className="text-sm font-semibold">Phase 8 · Policy Management</span>
            </div>
            <h1 className="mt-2 text-3xl font-bold text-slate-950">กฎความเสี่ยงและเส้นทางอนุมัติ</h1>
            <p className="mt-2 max-w-3xl text-sm text-slate-600">
              จัดการ policy แบบมี version ทดสอบก่อนเผยแพร่ และเก็บ policy snapshot สำหรับคำร้องที่ส่งแล้ว
            </p>
          </div>
          <Button variant="outline" onClick={() => createDraft.mutate()} disabled={createDraft.isPending || !draft}>
            <CopyPlus className="h-4 w-4" aria-hidden="true" /> สร้าง Draft ใหม่
          </Button>
        </div>
      </header>

      <section className="grid gap-4 border-b border-slate-200 pb-5 lg:grid-cols-[minmax(260px,0.7fr)_minmax(0,2fr)_auto] lg:items-end">
        <label className="text-sm font-semibold text-slate-700">
          Policy version
          <select
            className="mt-2 h-11 w-full border border-slate-300 bg-white px-3 font-normal outline-none focus:ring-2 focus:ring-blue-600"
            value={selectedId ?? ""}
            onChange={(event) => setSelectedId(event.target.value)}
          >
            {versions.data.items.map((item) => (
              <option key={item.id} value={item.id}>v{item.version} · {item.status} · {item.title}</option>
            ))}
          </select>
        </label>
        <div className="min-w-0">
          {draft ? (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge status={draft.status} />
                <span className="text-sm font-semibold">Version {draft.version}</span>
                <span className="text-xs text-slate-500">lock {draft.lock_version}</span>
                {dirty && <span className="text-xs font-semibold text-amber-700">มีการแก้ไขที่ยังไม่บันทึก</span>}
              </div>
              <p className="mt-2 truncate text-sm text-slate-600">{draft.description || "ไม่มีคำอธิบาย"}</p>
            </>
          ) : <span className="text-sm text-slate-500">กำลังโหลดรายละเอียด</span>}
        </div>
        <div className="flex flex-wrap gap-2 lg:justify-end">
          {editable && (
            <>
              <Button variant="outline" onClick={() => saveDraft.mutate()} disabled={!dirty || saveDraft.isPending}>
                <Save className="h-4 w-4" aria-hidden="true" /> บันทึก
              </Button>
              <Button
                onClick={() => window.confirm("ยืนยันการเผยแพร่ policy version นี้?") && publish.mutate()}
                disabled={dirty || publish.isPending}
              >
                <Send className="h-4 w-4" aria-hidden="true" /> Publish
              </Button>
            </>
          )}
          {draft?.status === "RETIRED" && (
            <Button
              variant="outline"
              onClick={() => window.confirm("สร้างและเผยแพร่ version ใหม่จาก policy นี้?") && rollback.mutate()}
              disabled={rollback.isPending}
            >
              <RotateCcw className="h-4 w-4" aria-hidden="true" /> Rollback
            </Button>
          )}
        </div>
      </section>

      {mutationError && <ErrorMessage error={mutationError} />}
      {detail.isPending && <PageMessage>กำลังโหลดรายละเอียด policy</PageMessage>}
      {detail.isError && <PageMessage error>ไม่สามารถโหลดรายละเอียด policy ได้</PageMessage>}

      {draft && (
        <>
          <div className="inline-flex border border-slate-300 bg-white p-1" role="tablist" aria-label="Policy editor views">
            <TabButton active={tab === "risk"} onClick={() => setTab("risk")} icon={<ShieldAlert className="h-4 w-4" />}>
              Risk Rules ({draft.risk_rules.length})
            </TabButton>
            <TabButton active={tab === "workflow"} onClick={() => setTab("workflow")} icon={<GitBranch className="h-4 w-4" />}>
              Approval Policy ({draft.workflow_rules.length})
            </TabButton>
            <TabButton active={tab === "changes"} onClick={() => setTab("changes")} icon={<FileDiff className="h-4 w-4" />}>
              Changes
            </TabButton>
            <TabButton active={tab === "simulate"} onClick={() => setTab("simulate")} icon={<Beaker className="h-4 w-4" />}>
              Simulation
            </TabButton>
          </div>

          {tab === "risk" && (
            <RiskRulesEditor
              rules={draft.risk_rules}
              disabled={!editable}
              onChange={(riskRules) => setDraft({ ...draft, risk_rules: riskRules })}
            />
          )}
          {tab === "workflow" && (
            <WorkflowRulesEditor
              rules={draft.workflow_rules}
              disabled={!editable}
              onChange={(workflowRules) => setDraft({ ...draft, workflow_rules: workflowRules })}
            />
          )}
          {tab === "changes" && (
            <PolicyDiffView current={draft} base={comparison.data} loading={comparison.isPending && Boolean(draft.based_on_id)} />
          )}
          {tab === "simulate" && (
            <SimulationView
              requestId={requestId}
              setRequestId={setRequestId}
              dirty={dirty}
              simulation={simulation}
            />
          )}
        </>
      )}
    </div>
  );
}

function PolicyDiffView({ current, base, loading }: { current: PolicyVersion; base: PolicyVersion | undefined; loading: boolean }) {
  if (!current.based_on_id) return <PageMessage>Policy version นี้ไม่มี base version สำหรับเปรียบเทียบ</PageMessage>;
  if (loading) return <PageMessage>กำลังเปรียบเทียบ policy versions</PageMessage>;
  if (!base) return <PageMessage error>ไม่สามารถโหลด base policy version ได้</PageMessage>;
  const risk = diffRules(current.risk_rules, base.risk_rules);
  const workflow = diffRules(current.workflow_rules, base.workflow_rules);
  return (
    <section aria-labelledby="policy-diff-title" className="max-w-5xl">
      <div className="border-b border-slate-300 pb-3">
        <h2 id="policy-diff-title" className="text-lg font-bold">Changes from version {base.version}</h2>
        <p className="mt-1 text-sm text-slate-500">เปรียบเทียบเนื้อหา rule จาก code เดียวกัน โดยไม่รวมสถานะ publication และ audit metadata</p>
      </div>
      <div className="mt-5 grid gap-8 lg:grid-cols-2">
        <DiffSection title="Risk rules" diff={risk} />
        <DiffSection title="Approval policies" diff={workflow} />
      </div>
    </section>
  );
}

interface RuleDiff {
  added: string[];
  changed: string[];
  removed: string[];
}

function diffRules<T extends { code: string }>(current: T[], base: T[]): RuleDiff {
  const currentByCode = new Map(current.map((rule) => [rule.code, rule]));
  const baseByCode = new Map(base.map((rule) => [rule.code, rule]));
  return {
    added: current.filter((rule) => !baseByCode.has(rule.code)).map((rule) => rule.code),
    changed: current
      .filter((rule) => baseByCode.has(rule.code) && JSON.stringify(rule) !== JSON.stringify(baseByCode.get(rule.code)))
      .map((rule) => rule.code),
    removed: base.filter((rule) => !currentByCode.has(rule.code)).map((rule) => rule.code),
  };
}

function DiffSection({ title, diff }: { title: string; diff: RuleDiff }) {
  const total = diff.added.length + diff.changed.length + diff.removed.length;
  return (
    <section>
      <h3 className="border-b border-slate-200 pb-2 font-bold">{title} <span className="text-sm font-normal text-slate-500">({total} changes)</span></h3>
      {total === 0 ? <p className="py-4 text-sm text-slate-500">ไม่มีการเปลี่ยนแปลง</p> : (
        <dl className="divide-y divide-slate-200 border-b border-slate-200 text-sm">
          <DiffRow label="Added" values={diff.added} color="text-emerald-700" />
          <DiffRow label="Changed" values={diff.changed} color="text-amber-800" />
          <DiffRow label="Removed" values={diff.removed} color="text-red-700" />
        </dl>
      )}
    </section>
  );
}

function DiffRow({ label, values, color }: { label: string; values: string[]; color: string }) {
  if (!values.length) return null;
  return <div className="grid grid-cols-[90px_1fr] gap-3 py-3"><dt className={`font-semibold ${color}`}>{label}</dt><dd className="break-words font-mono text-xs text-slate-700">{values.join(", ")}</dd></div>;
}

function RiskRulesEditor({ rules, disabled, onChange }: { rules: RiskPolicyRule[]; disabled: boolean; onChange: (rules: RiskPolicyRule[]) => void }) {
  const [selected, setSelected] = useState(0);
  useEffect(() => {
    if (selected >= rules.length) setSelected(Math.max(0, rules.length - 1));
  }, [rules.length, selected]);
  const rule = rules[selected];

  function update(value: RiskPolicyRule) {
    onChange(rules.map((item, index) => index === selected ? value : item));
  }
  function add() {
    const next = Math.max(0, ...rules.map((item) => item.priority)) + 10;
    onChange([...rules, {
      code: `NEW_RISK_RULE_${next}`,
      name: "กฎความเสี่ยงใหม่",
      description: "อธิบายเหตุผลที่กฎนี้เพิ่มคะแนนความเสี่ยง",
      priority: next,
      condition: defaultCondition(),
      score: 10,
      severity: "MEDIUM",
      enabled: true,
    }]);
    setSelected(rules.length);
  }

  return (
    <div className="grid gap-6 xl:grid-cols-[minmax(280px,0.75fr)_minmax(0,1.6fr)]">
      <section aria-labelledby="risk-rule-list-title">
        <div className="flex items-center justify-between border-b border-slate-300 pb-3">
          <h2 id="risk-rule-list-title" className="text-lg font-bold">Risk rules</h2>
          {!disabled && <Button size="icon" variant="outline" onClick={add} aria-label="เพิ่ม risk rule" title="เพิ่ม risk rule"><Plus className="h-4 w-4" /></Button>}
        </div>
        <div className="divide-y divide-slate-200 border-b border-slate-200">
          {rules.map((item, index) => (
            <button
              key={`${item.code}-${index}`}
              className={`w-full px-3 py-3 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-blue-600 ${selected === index ? "bg-blue-50" : "hover:bg-slate-50"}`}
              onClick={() => setSelected(index)}
            >
              <span className="flex items-center justify-between gap-3">
                <span className="truncate text-sm font-semibold">{item.name}</span>
                <span className="text-xs tabular-nums text-slate-500">+{item.score}</span>
              </span>
              <span className="mt-1 block truncate text-xs text-slate-500">{item.priority} · {item.code} · {item.enabled ? "ON" : "OFF"}</span>
            </button>
          ))}
        </div>
      </section>
      {rule ? (
        <section aria-labelledby="risk-rule-editor-title">
          <EditorHeading title="แก้ไข Risk Rule" enabled={rule.enabled} disabled={disabled} onEnabled={(enabled) => update({ ...rule, enabled })} />
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            <TextField label="ชื่อกฎ" value={rule.name} disabled={disabled} onChange={(name) => update({ ...rule, name })} />
            <TextField label="รหัสกฎ" value={rule.code} disabled={disabled} onChange={(code) => update({ ...rule, code: normalizeCode(code) })} />
            <NumberField label="Priority" value={rule.priority} disabled={disabled} min={1} onChange={(priority) => update({ ...rule, priority })} />
            <NumberField label="คะแนน" value={rule.score} disabled={disabled} min={0} max={100} onChange={(score) => update({ ...rule, score })} />
            <label className="text-sm font-semibold text-slate-700">Severity
              <select className={inputClass} value={rule.severity} disabled={disabled} onChange={(event) => update({ ...rule, severity: event.target.value as RiskPolicyRule["severity"] })}>
                <option value="LOW">LOW</option><option value="MEDIUM">MEDIUM</option><option value="HIGH">HIGH</option>
              </select>
            </label>
            <div className="md:col-span-2"><TextArea label="คำอธิบาย" value={rule.description} disabled={disabled} onChange={(description) => update({ ...rule, description })} /></div>
          </div>
          <ConditionEditor condition={rule.condition} disabled={disabled} onChange={(condition) => update({ ...rule, condition })} />
          {!disabled && rules.length > 1 && (
            <Button className="mt-5" variant="outline" onClick={() => onChange(rules.filter((_, index) => index !== selected))}>
              <Trash2 className="h-4 w-4" /> ลบกฎนี้
            </Button>
          )}
        </section>
      ) : <PageMessage error>Policy ต้องมี risk rule อย่างน้อยหนึ่งรายการ</PageMessage>}
    </div>
  );
}

function WorkflowRulesEditor({ rules, disabled, onChange }: { rules: WorkflowPolicyRule[]; disabled: boolean; onChange: (rules: WorkflowPolicyRule[]) => void }) {
  const [selected, setSelected] = useState(0);
  useEffect(() => {
    if (selected >= rules.length) setSelected(Math.max(0, rules.length - 1));
  }, [rules.length, selected]);
  const rule = rules[selected];
  function update(value: WorkflowPolicyRule) {
    onChange(rules.map((item, index) => index === selected ? value : item));
  }
  function add() {
    const next = Math.max(0, ...rules.map((item) => item.priority)) + 10;
    onChange([...rules, {
      code: `NEW_WORKFLOW_RULE_${next}`,
      name: "เส้นทางอนุมัติใหม่",
      description: "อธิบายกรณีที่ต้องใช้เส้นทางอนุมัตินี้",
      priority: next,
      condition: defaultCondition(),
      steps: [{ approval_type: "DATA_OWNER", label: "Data Owner", reason: "ตรวจสอบความเหมาะสมในการใช้ข้อมูล" }],
      enabled: true,
    }]);
    setSelected(rules.length);
  }
  return (
    <div className="grid gap-6 xl:grid-cols-[minmax(280px,0.75fr)_minmax(0,1.6fr)]">
      <section aria-labelledby="workflow-rule-list-title">
        <div className="flex items-center justify-between border-b border-slate-300 pb-3">
          <h2 id="workflow-rule-list-title" className="text-lg font-bold">Approval policies</h2>
          {!disabled && <Button size="icon" variant="outline" onClick={add} aria-label="เพิ่ม approval policy" title="เพิ่ม approval policy"><Plus className="h-4 w-4" /></Button>}
        </div>
        <div className="divide-y divide-slate-200 border-b border-slate-200">
          {rules.map((item, index) => (
            <button key={`${item.code}-${index}`} className={`w-full px-3 py-3 text-left ${selected === index ? "bg-blue-50" : "hover:bg-slate-50"}`} onClick={() => setSelected(index)}>
              <span className="block truncate text-sm font-semibold">{item.name}</span>
              <span className="mt-1 block truncate text-xs text-slate-500">{item.priority} · {item.steps.map((step) => step.approval_type).join(" → ")}</span>
            </button>
          ))}
        </div>
      </section>
      {rule ? (
        <section aria-labelledby="workflow-rule-editor-title">
          <EditorHeading title="แก้ไข Approval Policy" enabled={rule.enabled} disabled={disabled} onEnabled={(enabled) => update({ ...rule, enabled })} />
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            <TextField label="ชื่อ policy" value={rule.name} disabled={disabled} onChange={(name) => update({ ...rule, name })} />
            <TextField label="รหัส policy" value={rule.code} disabled={disabled} onChange={(code) => update({ ...rule, code: normalizeCode(code) })} />
            <NumberField label="Priority" value={rule.priority} disabled={disabled} min={1} onChange={(priority) => update({ ...rule, priority })} />
            <div className="md:col-span-2"><TextArea label="คำอธิบาย" value={rule.description} disabled={disabled} onChange={(description) => update({ ...rule, description })} /></div>
          </div>
          <ConditionEditor condition={rule.condition} disabled={disabled} onChange={(condition) => update({ ...rule, condition })} />
          <ApprovalStepsEditor steps={rule.steps} disabled={disabled} onChange={(steps) => update({ ...rule, steps })} />
          {!disabled && rules.length > 1 && (
            <Button className="mt-5" variant="outline" onClick={() => onChange(rules.filter((_, index) => index !== selected))}>
              <Trash2 className="h-4 w-4" /> ลบ policy นี้
            </Button>
          )}
        </section>
      ) : <PageMessage error>Policy ต้องมี approval policy อย่างน้อยหนึ่งรายการ</PageMessage>}
    </div>
  );
}

function ConditionEditor({ condition, disabled, onChange }: { condition: PolicyCondition; disabled: boolean; onChange: (condition: PolicyCondition) => void }) {
  function updatePredicate(index: number, predicate: PolicyPredicate) {
    onChange({ ...condition, predicates: condition.predicates.map((item, itemIndex) => itemIndex === index ? predicate : item) });
  }
  return (
    <fieldset className="mt-6 border-t border-slate-300 pt-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <legend className="text-sm font-bold text-slate-900">เงื่อนไข</legend>
        <label className="flex items-center gap-2 text-xs font-semibold text-slate-600">จับคู่
          <select className="h-9 border border-slate-300 bg-white px-2" value={condition.match} disabled={disabled} onChange={(event) => onChange({ ...condition, match: event.target.value as PolicyCondition["match"] })}>
            <option value="ALL">ทุกเงื่อนไข</option><option value="ANY">อย่างน้อยหนึ่งเงื่อนไข</option>
          </select>
        </label>
      </div>
      <div className="mt-3 space-y-3">
        {condition.predicates.map((predicate, index) => (
          <div key={index} className="grid gap-2 border-l-2 border-slate-200 pl-3 md:grid-cols-[1.3fr_0.8fr_1fr_auto]">
            <select className={compactInputClass} value={predicate.field} disabled={disabled} aria-label={`Condition field ${index + 1}`} onChange={(event) => {
              const field = event.target.value as PolicyField;
              updatePredicate(index, { field, operator: "eq", value: defaultValue(field) });
            }}>
              {fieldOptions.map((field) => <option key={field.value} value={field.value}>{field.label}</option>)}
            </select>
            <select className={compactInputClass} value={predicate.operator} disabled={disabled} aria-label={`Condition operator ${index + 1}`} onChange={(event) => {
              const operator = event.target.value as PolicyOperator;
              const current = Array.isArray(predicate.value) ? (predicate.value[0] ?? defaultValue(predicate.field)) : predicate.value;
              const value = operator === "in" ? [current] : operator === "contains" ? String(current) : current;
              updatePredicate(index, { ...predicate, operator, value });
            }}>
              <option value="eq">เท่ากับ</option><option value="neq">ไม่เท่ากับ</option>
              {!booleanFields.has(predicate.field) && <option value="in">อยู่ในรายการ</option>}
              {!booleanFields.has(predicate.field) && !numericFields.has(predicate.field) && <option value="contains">มีข้อความ</option>}
              {numericFields.has(predicate.field) && <><option value="gt">มากกว่า</option><option value="gte">มากกว่าหรือเท่ากับ</option><option value="lt">น้อยกว่า</option><option value="lte">น้อยกว่าหรือเท่ากับ</option></>}
            </select>
            <PredicateValue predicate={predicate} disabled={disabled} onChange={(value) => updatePredicate(index, { ...predicate, value })} />
            <Button size="icon" variant="ghost" disabled={disabled || condition.predicates.length === 1} onClick={() => onChange({ ...condition, predicates: condition.predicates.filter((_, itemIndex) => itemIndex !== index) })} aria-label={`ลบเงื่อนไข ${index + 1}`} title="ลบเงื่อนไข"><Trash2 className="h-4 w-4" /></Button>
          </div>
        ))}
      </div>
      {!disabled && condition.predicates.length < 20 && <Button className="mt-3" variant="outline" onClick={() => onChange({ ...condition, predicates: [...condition.predicates, defaultCondition().predicates[0]] })}><Plus className="h-4 w-4" /> เพิ่มเงื่อนไข</Button>}
    </fieldset>
  );
}

function PredicateValue({ predicate, disabled, onChange }: { predicate: PolicyPredicate; disabled: boolean; onChange: (value: PolicyValue) => void }) {
  if (booleanFields.has(predicate.field)) {
    return <select className={compactInputClass} value={String(predicate.value)} disabled={disabled} aria-label="Condition value" onChange={(event) => onChange(event.target.value === "true")}><option value="true">ใช่</option><option value="false">ไม่ใช่</option></select>;
  }
  if (predicate.field === "risk_level" && predicate.operator !== "in") {
    return <select className={compactInputClass} value={String(predicate.value)} disabled={disabled} aria-label="Condition value" onChange={(event) => onChange(event.target.value)}><option value="LOW">LOW</option><option value="MEDIUM">MEDIUM</option><option value="HIGH">HIGH</option></select>;
  }
  const listValue = Array.isArray(predicate.value) ? predicate.value.join(", ") : String(predicate.value);
  return <input className={compactInputClass} type={numericFields.has(predicate.field) && predicate.operator !== "in" ? "number" : "text"} value={listValue} disabled={disabled} aria-label="Condition value" onChange={(event) => {
    if (predicate.operator === "in") onChange(event.target.value.split(",").map((item) => parseValue(item.trim(), predicate.field)).filter((item) => item !== ""));
    else onChange(parseValue(event.target.value, predicate.field));
  }} />;
}

function ApprovalStepsEditor({ steps, disabled, onChange }: { steps: ApprovalPolicyStep[]; disabled: boolean; onChange: (steps: ApprovalPolicyStep[]) => void }) {
  function update(index: number, step: ApprovalPolicyStep) { onChange(steps.map((item, itemIndex) => itemIndex === index ? step : item)); }
  function move(index: number, offset: number) {
    const next = [...steps];
    [next[index], next[index + offset]] = [next[index + offset], next[index]];
    onChange(next);
  }
  return (
    <fieldset className="mt-6 border-t border-slate-300 pt-4">
      <legend className="text-sm font-bold text-slate-900">ลำดับผู้อนุมัติ</legend>
      <div className="mt-3 space-y-4">
        {steps.map((step, index) => (
          <div key={`${step.approval_type}-${index}`} className="grid gap-3 border-l-4 border-blue-700 pl-4 md:grid-cols-[150px_1fr_auto]">
            <label className="text-xs font-semibold text-slate-600">ขั้นที่ {index + 1}
              <select className={compactInputClass} value={step.approval_type} disabled={disabled} onChange={(event) => { const role = event.target.value as ApprovalType; update(index, { ...step, approval_type: role, label: approvalLabels[role] }); }}>
                {Object.entries(approvalLabels).map(([role, label]) => <option key={role} value={role}>{label}</option>)}
              </select>
            </label>
            <TextField label="เหตุผล" value={step.reason} disabled={disabled} onChange={(reason) => update(index, { ...step, reason })} compact />
            <div className="flex items-end gap-1">
              <Button size="icon" variant="ghost" disabled={disabled || index === 0} onClick={() => move(index, -1)} aria-label={`เลื่อนขั้นที่ ${index + 1} ขึ้น`}><ArrowUp className="h-4 w-4" /></Button>
              <Button size="icon" variant="ghost" disabled={disabled || index === steps.length - 1} onClick={() => move(index, 1)} aria-label={`เลื่อนขั้นที่ ${index + 1} ลง`}><ArrowDown className="h-4 w-4" /></Button>
              <Button size="icon" variant="ghost" disabled={disabled || steps.length === 1} onClick={() => onChange(steps.filter((_, itemIndex) => itemIndex !== index))} aria-label={`ลบขั้นที่ ${index + 1}`}><Trash2 className="h-4 w-4" /></Button>
            </div>
          </div>
        ))}
      </div>
      {!disabled && steps.length < 3 && <Button className="mt-4" variant="outline" onClick={() => onChange([...steps, { approval_type: "DATA_STEWARD", label: "Data Steward", reason: "ตรวจสอบการกำกับดูแลข้อมูล" }])}><Plus className="h-4 w-4" /> เพิ่มขั้นอนุมัติ</Button>}
    </fieldset>
  );
}

interface SimulationMutation {
  data: PolicySimulation | undefined;
  error: Error | null;
  isPending: boolean;
  mutate: () => void;
}

function SimulationView({ requestId, setRequestId, dirty, simulation }: { requestId: string; setRequestId: (value: string) => void; dirty: boolean; simulation: SimulationMutation }) {
  return (
    <section className="max-w-4xl" aria-labelledby="simulation-title">
      <div className="border-b border-slate-300 pb-3"><h2 id="simulation-title" className="text-lg font-bold">ทดสอบ Policy กับคำร้อง</h2></div>
      <div className="mt-5 flex flex-col gap-3 sm:flex-row sm:items-end">
        <TextField label="Request ID" value={requestId} onChange={setRequestId} placeholder="UUID ของคำร้อง" />
        <Button onClick={() => simulation.mutate()} disabled={!requestId.trim() || dirty || simulation.isPending}><Beaker className="h-4 w-4" /> ทดสอบ</Button>
      </div>
      {dirty && <p className="mt-3 text-sm text-amber-800">บันทึก draft ก่อนทดสอบเพื่อให้ผลตรงกับกฎล่าสุด</p>}
      {simulation.error && <ErrorMessage error={simulation.error} />}
      {simulation.data && (
        <div className="mt-6 space-y-6" aria-live="polite">
          <div className="grid grid-cols-3 divide-x divide-slate-200 border-y border-slate-200 py-4 text-center">
            <Metric label="Risk level" value={simulation.data.level} />
            <Metric label="Score" value={String(simulation.data.score)} />
            <Metric label="Review hours" value={String(simulation.data.estimated_review_hours)} />
          </div>
          <section><h3 className="font-bold">กฎที่ตรงเงื่อนไข</h3><ul className="mt-2 divide-y divide-slate-200 border-y border-slate-200">{simulation.data.reasons.map((reason) => <li key={reason.code} className="flex justify-between gap-4 py-3 text-sm"><span><strong>{reason.name}</strong><span className="mt-1 block text-xs text-slate-500">{reason.code}</span></span><span className="font-semibold">+{reason.score}</span></li>)}</ul></section>
          <section><h3 className="font-bold">เส้นทางอนุมัติ</h3><ol className="mt-2 divide-y divide-slate-200 border-y border-slate-200">{simulation.data.approval_route.map((step) => <li key={step.approval_type} className="flex gap-3 py-3 text-sm"><span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-blue-700 text-xs font-bold text-white">{step.sequence}</span><span><strong>{step.label}</strong><span className="mt-1 block text-xs text-slate-500">{step.reason}</span></span></li>)}</ol></section>
        </div>
      )}
    </section>
  );
}

function EditorHeading({ title, enabled, disabled, onEnabled }: { title: string; enabled: boolean; disabled: boolean; onEnabled: (enabled: boolean) => void }) {
  return <div className="flex items-center justify-between border-b border-slate-300 pb-3"><h2 className="text-lg font-bold">{title}</h2><label className="flex items-center gap-2 text-sm font-semibold"><input type="checkbox" checked={enabled} disabled={disabled} onChange={(event) => onEnabled(event.target.checked)} /> เปิดใช้งาน</label></div>;
}

function TextField({ label, value, disabled = false, onChange, placeholder, compact = false }: { label: string; value: string; disabled?: boolean; onChange: (value: string) => void; placeholder?: string; compact?: boolean }) {
  return <label className={`text-sm font-semibold text-slate-700 ${compact ? "text-xs" : ""}`}>{label}<input className={compact ? compactInputClass : inputClass} value={value} disabled={disabled} placeholder={placeholder} onChange={(event) => onChange(event.target.value)} /></label>;
}
function NumberField({ label, value, disabled, min, max, onChange }: { label: string; value: number; disabled: boolean; min?: number; max?: number; onChange: (value: number) => void }) {
  return <label className="text-sm font-semibold text-slate-700">{label}<input className={inputClass} type="number" value={value} disabled={disabled} min={min} max={max} onChange={(event) => onChange(Number(event.target.value))} /></label>;
}
function TextArea({ label, value, disabled, onChange }: { label: string; value: string; disabled: boolean; onChange: (value: string) => void }) {
  return <label className="text-sm font-semibold text-slate-700">{label}<textarea className="mt-2 min-h-24 w-full resize-y border border-slate-300 bg-white px-3 py-2 font-normal outline-none focus:ring-2 focus:ring-blue-600 disabled:bg-slate-100" value={value} disabled={disabled} onChange={(event) => onChange(event.target.value)} /></label>;
}
function TabButton({ active, onClick, icon, children }: { active: boolean; onClick: () => void; icon: ReactNode; children: ReactNode }) {
  return <button role="tab" aria-selected={active} className={`flex h-10 items-center gap-2 px-3 text-sm font-semibold ${active ? "bg-blue-700 text-white" : "text-slate-600 hover:bg-slate-100"}`} onClick={onClick}>{icon}{children}</button>;
}
function StatusBadge({ status }: { status: PolicyVersion["status"] }) {
  const color = status === "PUBLISHED" ? "bg-emerald-100 text-emerald-800" : status === "DRAFT" ? "bg-amber-100 text-amber-900" : "bg-slate-200 text-slate-700";
  return <span className={`inline-flex h-6 items-center px-2 text-xs font-bold ${color}`}>{status}</span>;
}
function Metric({ label, value }: { label: string; value: string }) { return <div><span className="block text-xs text-slate-500">{label}</span><strong className="mt-1 block text-xl">{value}</strong></div>; }
function PageMessage({ children, error = false }: { children: ReactNode; error?: boolean }) { return <p className={`border-l-4 p-4 text-sm ${error ? "border-red-600 bg-red-50 text-red-800" : "border-blue-600 bg-blue-50 text-blue-900"}`}>{children}</p>; }
function ErrorMessage({ error }: { error: unknown }) { return <p className="mt-4 border-l-4 border-red-600 bg-red-50 p-3 text-sm text-red-800" role="alert">{error instanceof ApiError ? error.detail : "ดำเนินการไม่สำเร็จ"}</p>; }

function defaultCondition(): PolicyCondition { return { match: "ALL", predicates: [{ field: "contains_personal_data", operator: "eq", value: true }] }; }
function defaultValue(field: PolicyField): PolicyValue { if (booleanFields.has(field)) return true; if (numericFields.has(field)) return 0; if (field === "risk_level") return "HIGH"; return ""; }
function parseValue(value: string, field: PolicyField): string | number { return numericFields.has(field) ? Number(value) : value; }
function normalizeCode(value: string): string { return value.toUpperCase().replace(/[^A-Z0-9_]/g, "_"); }

const inputClass = "mt-2 h-11 w-full border border-slate-300 bg-white px-3 font-normal outline-none focus:ring-2 focus:ring-blue-600 disabled:bg-slate-100";
const compactInputClass = "h-10 w-full min-w-0 border border-slate-300 bg-white px-2 text-sm outline-none focus:ring-2 focus:ring-blue-600 disabled:bg-slate-100";
