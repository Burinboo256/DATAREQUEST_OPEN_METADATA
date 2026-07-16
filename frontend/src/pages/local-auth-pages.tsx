import { useMutation } from "@tanstack/react-query";
import { ArrowLeft, MailCheck, ShieldCheck } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { ApiError, apiRequest } from "@/lib/api-client";

interface MessageResponse { message: string }

function AuthPage({ title, description, children }: { title: string; description: string; children: ReactNode }) {
  return (
    <main className="grid min-h-screen place-items-center bg-slate-50 px-5 py-10">
      <section className="w-full max-w-lg border border-slate-200 bg-white p-7 shadow-sm md:p-9" aria-labelledby="auth-page-title">
        <div className="flex items-center gap-3 text-blue-700"><ShieldCheck className="h-7 w-7" aria-hidden="true" /><span className="font-bold">SiDataReq</span></div>
        <h1 id="auth-page-title" className="mt-7 text-2xl font-bold text-slate-950">{title}</h1>
        <p className="mt-2 text-sm leading-6 text-slate-600">{description}</p>
        {children}
        <Link className="mt-7 inline-flex items-center gap-2 text-sm font-semibold text-blue-700" to="/login"><ArrowLeft className="h-4 w-4" aria-hidden="true" /> กลับไปหน้าเข้าสู่ระบบ</Link>
      </section>
    </main>
  );
}

const inputClass = "h-11 w-full rounded-md border border-slate-300 px-3 text-sm";

export function RegisterPage() {
  const [form, setForm] = useState({ email: "", password: "", display_name: "", department: "" });
  const register = useMutation({ mutationFn: () => apiRequest<MessageResponse>("/auth/register", { method: "POST", body: JSON.stringify(form) }) });
  return <AuthPage title="สมัครบัญชี" description="ระบบจะส่งลิงก์ยืนยันไปยังอีเมลที่ได้รับอนุญาต">
    {register.isSuccess ? <Success text="ส่งคำขอสมัครแล้ว กรุณาตรวจสอบอีเมลเพื่อเปิดใช้งานบัญชี" /> : <form className="mt-7 space-y-4" onSubmit={(event) => { event.preventDefault(); register.mutate(); }}>
      <Field label="ชื่อที่แสดง"><input className={inputClass} required minLength={2} value={form.display_name} onChange={(e) => setForm({ ...form, display_name: e.target.value })} /></Field>
      <Field label="หน่วยงาน"><input className={inputClass} required minLength={2} value={form.department} onChange={(e) => setForm({ ...form, department: e.target.value })} /></Field>
      <Field label="อีเมล"><input className={inputClass} type="email" autoComplete="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
      <Field label="รหัสผ่าน"><input className={inputClass} type="password" autoComplete="new-password" required minLength={12} maxLength={128} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /><span className="text-xs text-slate-500">อย่างน้อย 12 ตัวอักษร</span></Field>
      <MutationError error={register.error} /><Button className="w-full" disabled={register.isPending}>สมัครบัญชี</Button>
    </form>}
  </AuthPage>;
}

export function ConfirmEmailPage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const confirm = useMutation({ mutationFn: () => apiRequest<MessageResponse>("/auth/email/confirm", { method: "POST", body: JSON.stringify({ token }) }) });
  return <AuthPage title="ยืนยันอีเมล" description="เปิดใช้งานบัญชีด้วยลิงก์แบบใช้ครั้งเดียว">
    <div className="mt-7">{confirm.isSuccess ? <Success text="ยืนยันอีเมลสำเร็จ สามารถเข้าสู่ระบบได้แล้ว" /> : <><MutationError error={confirm.error} /><Button className="w-full" disabled={!token || confirm.isPending} onClick={() => confirm.mutate()}><MailCheck className="h-4 w-4" aria-hidden="true" />ยืนยันอีเมล</Button></>}</div>
  </AuthPage>;
}

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const forgot = useMutation({ mutationFn: () => apiRequest<MessageResponse>("/auth/password/forgot", { method: "POST", body: JSON.stringify({ email }) }) });
  return <AuthPage title="ลืมรหัสผ่าน" description="หากบัญชีมีอยู่ ระบบจะส่งลิงก์ตั้งรหัสผ่านใหม่ทางอีเมล">
    {forgot.isSuccess ? <Success text="รับคำขอแล้ว กรุณาตรวจสอบอีเมล" /> : <form className="mt-7 space-y-4" onSubmit={(event) => { event.preventDefault(); forgot.mutate(); }}><Field label="อีเมล"><input className={inputClass} type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field><MutationError error={forgot.error} /><Button className="w-full" disabled={forgot.isPending}>ส่งลิงก์ตั้งรหัสผ่านใหม่</Button></form>}
  </AuthPage>;
}

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const reset = useMutation({ mutationFn: () => apiRequest<MessageResponse>("/auth/password/reset", { method: "POST", body: JSON.stringify({ token, password }) }) });
  function submit(event: FormEvent) { event.preventDefault(); reset.mutate(); }
  return <AuthPage title="ตั้งรหัสผ่านใหม่" description="ลิงก์นี้ใช้ได้ครั้งเดียวและมีเวลาจำกัด">
    {reset.isSuccess ? <Success text="ตั้งรหัสผ่านใหม่สำเร็จ กรุณาเข้าสู่ระบบอีกครั้ง" /> : <form className="mt-7 space-y-4" onSubmit={submit}><Field label="รหัสผ่านใหม่"><input className={inputClass} type="password" autoComplete="new-password" required minLength={12} maxLength={128} value={password} onChange={(e) => setPassword(e.target.value)} /></Field><MutationError error={reset.error} /><Button className="w-full" disabled={!token || reset.isPending}>บันทึกรหัสผ่านใหม่</Button></form>}
  </AuthPage>;
}

function Field({ label, children }: { label: string; children: ReactNode }) { return <label className="block space-y-2 text-sm font-semibold text-slate-800"><span>{label}</span>{children}</label>; }
function Success({ text }: { text: string }) { return <p className="mt-7 border-l-4 border-emerald-600 bg-emerald-50 p-4 text-sm text-emerald-900" role="status">{text}</p>; }
function MutationError({ error }: { error: Error | null }) { if (!error) return null; return <p className="border-l-4 border-red-600 bg-red-50 p-3 text-sm text-red-800" role="alert">{error instanceof ApiError ? error.detail : "ไม่สามารถดำเนินการได้"}</p>; }
