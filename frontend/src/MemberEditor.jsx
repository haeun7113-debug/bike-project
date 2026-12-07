import React, { useState } from "react";
import { validateNewPassword } from "./access.js";

const profileFields = [
  ["display_name", "표시 이름", "text"],
  ["email", "이메일", "email"],
  ["phone", "휴대전화 번호 (선택)", "tel"],
];
const registrationFields = [
  ["login_id", "아이디", "text"],
  ...profileFields,
  ["password", "비밀번호 (12~128자)", "password"],
  ["password_confirm", "비밀번호 확인", "password"],
];

export default function MemberEditor({ editor, roles, request, token, editable, onClose, onSaved }) {
  const { creating, member } = editor;
  const fields = creating ? registrationFields : profileFields;
  const [form, setForm] = useState(() => Object.fromEntries(fields.map(([key]) => [key, member?.[key] || ""])));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function save(event) {
    event.preventDefault();
    if (!editable || busy) return;
    setBusy(true);
    setError("");
    try {
      if (creating) validateNewPassword(form.password, form.password_confirm);
      const saved = await request(creating ? "/api/admin/users" : `/api/admin/users/${member.id}`, {
        method: creating ? "POST" : "PATCH",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": token },
        body: JSON.stringify(form),
      });
      if (!creating) setForm(Object.fromEntries(fields.map(([key]) => [key, saved[key] || ""])));
      await onSaved(saved);
    } catch (e) {
      if (e.status !== 401) setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel member-panel">
      <h2>{creating ? "신규 사용자 등록" : "회원 상세"}</h2>
      {member && <dl>
        <dt>아이디</dt><dd>{member.login_id}</dd>
        <dt>역할</dt><dd>{roles.find(({ code }) => code === member.role)?.name}</dd>
        <dt>상태</dt><dd>{member.active ? "활성" : "비활성"}</dd>
        <dt>위임 관리자 ID</dt><dd>{member.manager_id ?? "—"}</dd>
        <dt>등록일</dt><dd>{member.created_at}</dd>
        <dt>등록 경로</dt>
        <dd>{{ admin: "관리자 등록", self: "직접 가입", seed: "초기 설정" }[member.registration_source] || member.registration_source}</dd>
      </dl>}
      <form onSubmit={save}>
        {fields.map(([key, label, type]) => (
          <label key={key}>
            {label}
            <input type={type} value={form[key]} readOnly={!editable || busy}
              required={key !== "phone"} autoComplete={type === "password" ? "new-password" : undefined}
              onChange={(e) => setForm((old) => ({ ...old, [key]: e.target.value }))} />
          </label>
        ))}
        {error && <p className="member-error" role="alert">{error}</p>}
        <div className="member-actions">
          {editable && <button type="submit" disabled={busy}>{creating ? "등록" : "저장"}</button>}
          <button type="button" disabled={busy} onClick={onClose}>닫기</button>
        </div>
      </form>
    </section>
  );
}
