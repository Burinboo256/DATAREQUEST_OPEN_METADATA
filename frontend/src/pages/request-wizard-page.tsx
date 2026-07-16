import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, ArrowRight, Save, Send, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import type { Dispatch, ReactNode, SetStateAction } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useCurrentUser } from "@/features/auth/role-switcher";
import { useBasket } from "@/features/catalog/basket-context";
import { ApiError, apiRequest } from "@/lib/api-client";
import type {
  CatalogAssetDetail,
  RequestAssetSelection,
  RequestDetail,
} from "@/types/api";

const steps = [
  { key: "catalog", label: "เลือกข้อมูล" },
  { key: "metadata", label: "ตรวจ Metadata" },
  { key: "purpose", label: "ระบุวัตถุประสงค์" },
  { key: "governance", label: "ธรรมาภิบาล" },
  { key: "confirm", label: "ยืนยันและส่ง" },
] as const;

interface WizardAsset extends RequestAssetSelection {
  display_name: string;
  fully_qualified_name: string;
}

interface RequestFormState {
  title: string;
  business_purpose: string;
  expected_outcome: string;
  project_name: string;
  existing_reports_insufficient_reason: string;
  department: string;
  usage_type: string;
  access_type: string;
  requested_start_date: string;
  requested_end_date: string;
  retention_period_days: string;
  contains_personal_data: boolean;
  external_sharing: boolean;
  external_recipients: string;
  data_protection_measures: string;
  estimated_volume: string;
  urgency: string;
  declarations: Record<string, boolean>;
}

const emptyForm: RequestFormState = {
  title: "",
  business_purpose: "",
  expected_outcome: "",
  project_name: "",
  existing_reports_insufficient_reason: "",
  department: "",
  usage_type: "ANALYTICS",
  access_type: "SECURE_EXPORT",
  requested_start_date: "",
  requested_end_date: "",
  retention_period_days: "90",
  contains_personal_data: false,
  external_sharing: false,
  external_recipients: "",
  data_protection_measures: "",
  estimated_volume: "MEDIUM",
  urgency: "NORMAL",
  declarations: {},
};

const declarations = [
  ["purpose_only", "ใช้ข้อมูลตามวัตถุประสงค์ที่ได้รับอนุมัติเท่านั้น"],
  ["no_forwarding", "ไม่ส่งต่อข้อมูลโดยไม่ได้รับอนุญาต"],
  ["protect_personal_data", "ปกป้องข้อมูลส่วนบุคคลตามมาตรการที่กำหนด"],
  ["delete_on_expiry", "ลบข้อมูลหรือยกเลิกสิทธิ์เมื่อครบกำหนด"],
  ["report_issues", "รายงานปัญหาข้อมูลผ่านระบบ"],
] as const;

export function RequestWizardPage() {
  const { requestId } = useParams();
  const isEdit = Boolean(requestId);
  const basket = useBasket();
  const currentUser = useCurrentUser();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const existing = useQuery({
    queryKey: ["requests", "detail", requestId],
    queryFn: () => apiRequest<RequestDetail>(`/requests/${requestId ?? ""}`),
    enabled: isEdit,
  });
  const initialAssets = useMemo<WizardAsset[]>(
    () =>
      basket.assets.map((asset) => ({
        entity_id: asset.id,
        entity_type: asset.entity_type,
        display_name: asset.display_name,
        fully_qualified_name: asset.fully_qualified_name,
        requested_columns: [],
        row_filter_description: null,
        requested_date_range: null,
        access_level: "READ_ONLY",
        purpose_specific_notes: null,
      })),
    [basket.assets],
  );
  const [form, setForm] = useState<RequestFormState>({
    ...emptyForm,
    department: currentUser.data?.department ?? "",
  });
  const [assets, setAssets] = useState<WizardAsset[]>(initialAssets);
  const [assetsDirty, setAssetsDirty] = useState(!isEdit);
  const [step, setStep] = useState(0);
  const [draft, setDraft] = useState<{ id: string; version: number; requestNumber: string } | null>(null);
  const [loadedId, setLoadedId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!existing.data || loadedId === existing.data.id) return;
    const data = existing.data;
    setForm({
      title: data.title,
      business_purpose: data.business_purpose,
      expected_outcome: data.expected_outcome ?? "",
      project_name: data.project_name ?? "",
      existing_reports_insufficient_reason: data.existing_reports_insufficient_reason ?? "",
      department: data.department,
      usage_type: data.usage_type ?? "ANALYTICS",
      access_type: data.access_type ?? "SECURE_EXPORT",
      requested_start_date: data.requested_start_date ?? "",
      requested_end_date: data.requested_end_date ?? "",
      retention_period_days: data.retention_period_days?.toString() ?? "90",
      contains_personal_data: data.contains_personal_data,
      external_sharing: data.external_sharing,
      external_recipients: data.external_recipients ?? "",
      data_protection_measures: data.data_protection_measures ?? "",
      estimated_volume: data.estimated_volume ?? "MEDIUM",
      urgency: data.urgency,
      declarations: data.declarations,
    });
    setAssets(
      data.assets.map((asset) => ({
        entity_id: asset.entity_id,
        entity_type: asset.entity_type,
        display_name: asset.display_name,
        fully_qualified_name: asset.fully_qualified_name,
        requested_columns: asset.requested_columns,
        row_filter_description: asset.row_filter_description,
        requested_date_range: asset.requested_date_range,
        access_level: asset.access_level,
        purpose_specific_notes: asset.purpose_specific_notes,
      })),
    );
    setDraft({ id: data.id, version: data.version, requestNumber: data.request_number });
    setAssetsDirty(false);
    setLoadedId(data.id);
  }, [existing.data, loadedId]);

  useEffect(() => {
    if (!form.department && currentUser.data?.department) {
      setForm((current) => ({ ...current, department: currentUser.data?.department ?? "" }));
    }
  }, [currentUser.data?.department, form.department]);

  function payload(currentStep: string, includeAssets: boolean) {
    const fields = {
      ...form,
      retention_period_days: form.retention_period_days ? Number(form.retention_period_days) : null,
      expected_outcome: form.expected_outcome || null,
      project_name: form.project_name || null,
      existing_reports_insufficient_reason: form.existing_reports_insufficient_reason || null,
      external_recipients: form.external_recipients || null,
      data_protection_measures: form.data_protection_measures || null,
      requested_start_date: form.requested_start_date || null,
      requested_end_date: form.requested_end_date || null,
      current_step: currentStep,
    };
    if (!includeAssets) return fields;
    return {
      ...fields,
      assets: assets.map((asset) => ({
        entity_id: asset.entity_id,
        entity_type: asset.entity_type,
        requested_columns: asset.requested_columns,
        row_filter_description: asset.row_filter_description,
        requested_date_range: asset.requested_date_range,
        access_level: asset.access_level,
        purpose_specific_notes: asset.purpose_specific_notes,
      })),
    };
  }

  async function saveDraft(currentStep = steps[step].key) {
    setSaving(true);
    setError("");
    try {
      const saved = draft
        ? await apiRequest<RequestDetail>(`/requests/${draft.id}`, {
            method: "PATCH",
            body: JSON.stringify({
              version: draft.version,
              ...payload(currentStep, assetsDirty),
            }),
          })
        : await apiRequest<RequestDetail>("/requests", {
            method: "POST",
            body: JSON.stringify(payload(currentStep, true)),
          });
      setDraft({ id: saved.id, version: saved.version, requestNumber: saved.request_number });
      setSaveMessage(`บันทึกร่าง ${new Date().toLocaleTimeString("th-TH")}`);
      setAssetsDirty(false);
      void queryClient.invalidateQueries({ queryKey: ["requests", "list"] });
      return saved;
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "ไม่สามารถบันทึกร่างได้");
      return null;
    } finally {
      setSaving(false);
    }
  }

  async function nextStep() {
    if (step === 0 && assets.length === 0) {
      setError("กรุณาเลือกข้อมูลอย่างน้อย 1 รายการ");
      return;
    }
    const next = Math.min(step + 1, steps.length - 1);
    const saved = await saveDraft(steps[next].key);
    if (saved) setStep(next);
  }

  async function submit() {
    const saved = await saveDraft("confirm");
    if (!saved) return;
    setSaving(true);
    try {
      await apiRequest(`/requests/${saved.id}/submit`, {
        method: "POST",
        body: JSON.stringify({ version: saved.version }),
      });
      basket.clear();
      void queryClient.invalidateQueries({ queryKey: ["requests"] });
      void navigate(`/requests/${saved.id}`, { replace: true });
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "ไม่สามารถส่งคำร้องได้");
    } finally {
      setSaving(false);
    }
  }

  if (isEdit && existing.isPending) return <p className="text-sm text-slate-600">กำลังโหลดร่างคำร้อง</p>;
  if (isEdit && existing.isError) return <p className="border border-red-200 bg-red-50 p-5 text-sm text-red-800">ไม่พบร่างคำร้องหรือไม่มีสิทธิ์แก้ไข</p>;
  if (isEdit && existing.data && !existing.data.can_edit) return <p className="border border-amber-300 bg-amber-50 p-5 text-sm text-amber-900">คำร้องนี้ไม่สามารถแก้ไขได้</p>;

  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-4 border-b border-slate-200 pb-5 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-sm font-semibold text-blue-700">{draft?.requestNumber ?? "New Data Request"}</p>
          <h1 className="mt-1 text-2xl font-bold text-slate-950">{isEdit ? "แก้ไขร่างคำร้อง" : "สร้างคำร้องขอข้อมูล"}</h1>
        </div>
        <div className="flex items-center gap-3 text-xs text-slate-500">
          {saveMessage && <span>{saveMessage}</span>}
          <Button variant="outline" onClick={() => void saveDraft()} disabled={saving}><Save className="h-4 w-4" /> บันทึกร่าง</Button>
        </div>
      </header>

      <ol className="grid grid-cols-5 overflow-x-auto border-y border-slate-200 bg-white">
        {steps.map((item, index) => (
          <li key={item.key} className={`min-w-32 border-r border-slate-200 px-3 py-3 last:border-r-0 ${index === step ? "bg-blue-50" : ""}`}>
            <button className="w-full text-left" onClick={() => index <= step && setStep(index)} disabled={index > step}>
              <span className={`text-xs font-bold ${index === step ? "text-blue-700" : "text-slate-400"}`}>{index + 1}</span>
              <span className="mt-1 block text-xs font-semibold text-slate-800">{item.label}</span>
            </button>
          </li>
        ))}
      </ol>

      {error && <div className="flex items-start gap-2 border border-red-200 bg-red-50 p-4 text-sm text-red-800"><AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" /> {error}</div>}

      <div className="min-h-[420px]">
        {step === 0 && (
          <SelectAssetsStep
            assets={assets}
            setAssets={(next) => {
              setAssets(next);
              setAssetsDirty(true);
            }}
          />
        )}
        {step === 1 && (
          <MetadataStep
            assets={assets}
            setAssets={(next) => {
              setAssets(next);
              setAssetsDirty(true);
            }}
          />
        )}
        {step === 2 && <PurposeStep form={form} setForm={setForm} />}
        {step === 3 && <GovernanceStep form={form} setForm={setForm} assets={assets} />}
        {step === 4 && <ConfirmStep form={form} assets={assets} />}
      </div>

      <footer className="flex items-center justify-between border-t border-slate-200 pt-5">
        <Button variant="outline" onClick={() => (step === 0 ? void navigate("/catalog") : setStep(step - 1))}>
          <ArrowLeft className="h-4 w-4" /> {step === 0 ? "กลับไป Catalog" : "ย้อนกลับ"}
        </Button>
        {step < steps.length - 1 ? (
          <Button onClick={() => void nextStep()} disabled={saving}>ถัดไป <ArrowRight className="h-4 w-4" /></Button>
        ) : (
          <Button onClick={() => void submit()} disabled={saving}><Send className="h-4 w-4" /> ส่งคำร้อง</Button>
        )}
      </footer>
    </div>
  );
}

function SelectAssetsStep({ assets, setAssets }: { assets: WizardAsset[]; setAssets: (assets: WizardAsset[]) => void }) {
  return (
    <section>
      <div className="flex items-end justify-between gap-4"><div><h2 className="text-lg font-bold">ข้อมูลที่เลือก</h2><p className="mt-1 text-sm text-slate-600">{assets.length} รายการ</p></div><Button asChild variant="outline"><Link to="/catalog">เพิ่มจาก Catalog</Link></Button></div>
      {assets.length === 0 ? <div className="mt-5 border-y border-slate-200 py-14 text-center"><p className="text-sm text-slate-600">ยังไม่ได้เลือกข้อมูล</p><Link className="mt-3 inline-block text-sm font-semibold text-blue-700" to="/catalog">ค้นหา Data Catalog</Link></div> : (
        <div className="mt-5 divide-y divide-slate-200 border-y border-slate-200 bg-white">
          {assets.map((asset) => <div key={asset.entity_id} className="flex items-start gap-3 px-4 py-4"><div className="min-w-0 flex-1"><p className="font-semibold text-slate-900">{asset.display_name}</p><p className="mt-1 break-all text-xs text-slate-500">{asset.fully_qualified_name}</p></div><Button variant="ghost" size="icon" onClick={() => setAssets(assets.filter((item) => item.entity_id !== asset.entity_id))} aria-label={`นำ ${asset.display_name} ออก`}><X className="h-4 w-4" /></Button></div>)}
        </div>
      )}
    </section>
  );
}

function MetadataStep({ assets, setAssets }: { assets: WizardAsset[]; setAssets: (assets: WizardAsset[]) => void }) {
  return <section><h2 className="text-lg font-bold">ตรวจสอบ Metadata</h2><div className="mt-5 divide-y divide-slate-200 border-y border-slate-200 bg-white">{assets.map((asset) => <AssetMetadata key={asset.entity_id} asset={asset} onChange={(next) => setAssets(assets.map((item) => item.entity_id === next.entity_id ? next : item))} />)}</div></section>;
}

function AssetMetadata({ asset, onChange }: { asset: WizardAsset; onChange: (asset: WizardAsset) => void }) {
  const detail = useQuery({ queryKey: ["catalog", "detail", asset.entity_type, asset.entity_id], queryFn: () => apiRequest<CatalogAssetDetail>(`/catalog/entities/${asset.entity_type}/${asset.entity_id}`) });
  return <div className="px-4 py-5"><div className="flex flex-wrap items-center gap-2"><h3 className="font-bold text-slate-950">{asset.display_name}</h3><Badge>{asset.entity_type}</Badge></div>{detail.data ? <><div className="mt-4 grid gap-4 text-sm md:grid-cols-4"><Meta label="เจ้าของ" value={detail.data.owners[0]?.display_name ?? "ยังไม่ระบุ"} /><Meta label="Domain" value={detail.data.domains[0]?.display_name ?? "ยังไม่ระบุ"} /><Meta label="Sensitivity" value={detail.data.sensitivity} /><Meta label="Data Quality" value={detail.data.quality.message} /></div>{detail.data.columns.length > 0 && <div className="mt-5"><h4 className="text-sm font-bold text-slate-800">Columns ที่ต้องการ</h4><div className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">{detail.data.columns.map((column) => <label key={column.name} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={asset.requested_columns.includes(column.name)} onChange={(event) => onChange({ ...asset, requested_columns: event.target.checked ? [...asset.requested_columns, column.name] : asset.requested_columns.filter((name) => name !== column.name) })} /> {column.name}</label>)}</div></div>}<label className="mt-5 block"><span className="text-sm font-bold text-slate-800">เงื่อนไขกรองแถว</span><textarea className={`${textareaClass} mt-2`} value={asset.row_filter_description ?? ""} onChange={(event) => onChange({ ...asset, row_filter_description: event.target.value || null })} /></label></> : <p className="mt-3 text-sm text-amber-800">ข้อมูลนี้ไม่พร้อมใช้งาน</p>}</div>;
}

function Meta({ label, value }: { label: string; value: string }) { return <div><span className="text-xs font-semibold text-slate-500">{label}</span><p className="mt-1 text-slate-800">{value}</p></div>; }

function PurposeStep({ form, setForm }: { form: RequestFormState; setForm: (value: RequestFormState) => void }) {
  const field = (name: keyof RequestFormState, value: string | boolean) => setForm({ ...form, [name]: value });
  return <section><h2 className="text-lg font-bold">วัตถุประสงค์และรูปแบบการใช้</h2><div className="mt-5 grid gap-5 md:grid-cols-2">
    <Field label="ชื่อคำร้อง" required wide><input className={inputClass} value={form.title} onChange={(e) => field("title", e.target.value)} /></Field>
    <Field label="วัตถุประสงค์ทางธุรกิจ" required wide><textarea className={textareaClass} value={form.business_purpose} onChange={(e) => field("business_purpose", e.target.value)} /></Field>
    <Field label="ผลลัพธ์ที่คาดหวัง"><textarea className={textareaClass} value={form.expected_outcome} onChange={(e) => field("expected_outcome", e.target.value)} /></Field>
    <Field label="เหตุผลที่รายงานเดิมไม่เพียงพอ"><textarea className={textareaClass} value={form.existing_reports_insufficient_reason} onChange={(e) => field("existing_reports_insufficient_reason", e.target.value)} /></Field>
    <Field label="โครงการ"><input className={inputClass} value={form.project_name} onChange={(e) => field("project_name", e.target.value)} /></Field>
    <Field label="หน่วยงาน" required><input className={inputClass} value={form.department} onChange={(e) => field("department", e.target.value)} /></Field>
    <Field label="รูปแบบการใช้"><select className={inputClass} value={form.usage_type} onChange={(e) => field("usage_type", e.target.value)}><option value="ANALYTICS">Analytics</option><option value="RESEARCH">Research</option><option value="OPERATIONS">Operations</option></select></Field>
    <Field label="ประเภทการเข้าถึง"><select className={inputClass} value={form.access_type} onChange={(e) => field("access_type", e.target.value)}><option value="SECURE_EXPORT">Secure export</option><option value="READ_ONLY">Read only</option><option value="DASHBOARD">Dashboard</option></select></Field>
    <Field label="วันที่เริ่มใช้"><input type="date" className={inputClass} value={form.requested_start_date} onChange={(e) => field("requested_start_date", e.target.value)} /></Field>
    <Field label="วันที่สิ้นสุด"><input type="date" className={inputClass} value={form.requested_end_date} onChange={(e) => field("requested_end_date", e.target.value)} /></Field>
    <Field label="Retention (วัน)"><input type="number" min="1" max="3650" className={inputClass} value={form.retention_period_days} onChange={(e) => field("retention_period_days", e.target.value)} /></Field>
    <Field label="ปริมาณข้อมูล"><select className={inputClass} value={form.estimated_volume} onChange={(e) => field("estimated_volume", e.target.value)}><option value="SMALL">Small</option><option value="MEDIUM">Medium</option><option value="LARGE">Large</option></select></Field>
    <Field label="มาตรการปกป้องข้อมูล" required wide><textarea className={textareaClass} value={form.data_protection_measures} onChange={(e) => field("data_protection_measures", e.target.value)} /></Field>
    <label className="flex items-center gap-3 text-sm font-medium"><input type="checkbox" checked={form.contains_personal_data} onChange={(e) => field("contains_personal_data", e.target.checked)} /> ต้องการข้อมูลส่วนบุคคล</label>
    <label className="flex items-center gap-3 text-sm font-medium"><input type="checkbox" checked={form.external_sharing} onChange={(e) => field("external_sharing", e.target.checked)} /> มีการส่งต่อภายนอก</label>
    {form.external_sharing && <Field label="ผู้รับข้อมูลภายนอก" required wide><textarea className={textareaClass} value={form.external_recipients} onChange={(e) => field("external_recipients", e.target.value)} /></Field>}
  </div></section>;
}

function GovernanceStep({ form, setForm, assets }: { form: RequestFormState; setForm: Dispatch<SetStateAction<RequestFormState>>; assets: WizardAsset[] }) {
  return <section><h2 className="text-lg font-bold">ตรวจสอบด้านธรรมาภิบาล</h2><div className="mt-5 grid gap-6 lg:grid-cols-2"><div className="border-l-4 border-blue-600 bg-blue-50 p-4"><h3 className="font-bold text-blue-950">การประเมินความเสี่ยง</h3><p className="mt-2 text-sm leading-6 text-blue-900">ระบบจะประเมินความเสี่ยงและกำหนดสายอนุมัติหลังส่งคำร้อง</p><p className="mt-3 text-sm text-blue-900">ข้อมูลที่เลือก {assets.length} รายการ · Personal data: {form.contains_personal_data ? "ใช่" : "ไม่ใช่"}</p></div><div><h3 className="font-bold text-slate-950">คำรับรอง</h3><div className="mt-3 space-y-3">{declarations.map(([key, label]) => <label key={key} className="flex items-start gap-3 text-sm leading-6"><input className="mt-1" type="checkbox" checked={form.declarations[key] ?? false} onChange={(e) => setForm((current) => ({ ...current, declarations: { ...current.declarations, [key]: e.target.checked } }))} /><span>{label}</span></label>)}</div></div></div></section>;
}

function ConfirmStep({ form, assets }: { form: RequestFormState; assets: WizardAsset[] }) {
  return <section><h2 className="text-lg font-bold">สรุปคำร้อง</h2><div className="mt-5 grid gap-6 border-y border-slate-200 py-6 md:grid-cols-2"><Meta label="ชื่อคำร้อง" value={form.title || "ยังไม่ระบุ"} /><Meta label="หน่วยงาน" value={form.department || "ยังไม่ระบุ"} /><Meta label="วัตถุประสงค์" value={form.business_purpose || "ยังไม่ระบุ"} /><Meta label="ประเภทการเข้าถึง" value={form.access_type} /><Meta label="ช่วงเวลา" value={form.requested_start_date && form.requested_end_date ? `${form.requested_start_date} ถึง ${form.requested_end_date}` : "ยังไม่ระบุ"} /><Meta label="ข้อมูลที่เลือก" value={`${assets.length} รายการ`} /></div><div className="mt-6"><h3 className="font-bold">รายการข้อมูล</h3><ul className="mt-3 divide-y divide-slate-100 border-y border-slate-200">{assets.map((asset) => <li key={asset.entity_id} className="px-3 py-3 text-sm">{asset.display_name}</li>)}</ul></div></section>;
}

const inputClass = "h-11 w-full rounded-md border border-slate-300 bg-white px-3 text-sm outline-none focus:ring-2 focus:ring-blue-600";
const textareaClass = "min-h-24 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-blue-600";

function Field({ label, required, wide, children }: { label: string; required?: boolean; wide?: boolean; children: ReactNode }) {
  return <label className={`block ${wide ? "md:col-span-2" : ""}`}><span className="mb-2 block text-sm font-semibold text-slate-800">{label}{required && <span className="text-red-600"> *</span>}</span>{children}</label>;
}
