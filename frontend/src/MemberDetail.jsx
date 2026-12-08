import React from "react";

export default function MemberDetail({ member, roles, onClose }) {
  const sources = { admin: "관리자 등록", self: "직접 가입", seed: "초기 설정" };

  return (
    <section className="panel member-panel">
      <h2>회원 상세</h2>
      <dl>
        <dt>아이디</dt><dd>{member.login_id}</dd>
        <dt>표시 이름</dt><dd>{member.display_name}</dd>
        <dt>이메일</dt><dd>{member.email}</dd>
        <dt>휴대전화 번호</dt><dd>{member.phone || "—"}</dd>
        <dt>역할</dt><dd>{roles.find(({ code }) => code === member.role)?.name ?? member.role}</dd>
        <dt>상태</dt><dd>{member.active ? "활성" : "비활성"}</dd>
        <dt>위임 관리자 ID</dt><dd>{member.manager_id ?? "—"}</dd>
        <dt>가입일</dt><dd>{member.created_at}</dd>
        <dt>등록 경로</dt><dd>{sources[member.registration_source] ?? member.registration_source}</dd>
      </dl>
      <button type="button" onClick={onClose}>닫기</button>
    </section>
  );
}
