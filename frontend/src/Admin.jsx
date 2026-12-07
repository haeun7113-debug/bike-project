import React, { useEffect, useState } from "react";
import MemberEditor from "./MemberEditor.jsx";
import { filterMembers } from "./access.js";

const permissionLabels = [
  ["can_access", "메뉴 접근"],
  ["can_read", "조회"],
  ["can_create", "등록"],
  ["can_update", "수정"],
  ["can_download", "다운로드"],
  ["can_apply_file", "파일 반영"],
];

const roleRank = { super_admin: 0, middle_admin: 1, admin: 2, user: 3 };

const roles = [
  { code: "super_admin", name: "최고관리자" },
  { code: "middle_admin", name: "중간관리자" },
  { code: "admin", name: "일반 관리자" },
  { code: "user", name: "사용자" },
];

export default function Admin({ request, token, user: actor, menu, onExpired, onMenuChange }) {
  const settingsScreen = menu.code === "admin_permissions";
  const { can_read: canRead, can_create: canCreate, can_update: canUpdate } = menu;
  const [filters, setFilters] = useState({ q: "", role: "", active: "" });
  const [editor, setEditor] = useState(null);
  const [settings, setSettings] = useState(null);
  const [users, setUsers] = useState([]);
  const [events, setEvents] = useState([]);
  const [selectedRole, setSelectedRole] = useState("user");
  const [menuEdits, setMenuEdits] = useState({});
  const [roleEdits, setRoleEdits] = useState({});
  const [scopeEdits, setScopeEdits] = useState({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);

  async function load(signal) {
    setLoading(true);
    setError("");
    try {
      const [userData, permissionData, auditData] = await Promise.all([
        !settingsScreen && canRead ? request("/api/admin/users/scoped", { signal }) : { users: [] },
        settingsScreen && canRead ? request("/api/admin/settings", { signal }) : null,
        settingsScreen && canRead ? request("/api/admin/audit", { signal }) : { events: [] },
      ]);
      if (signal?.aborted) return;
      setSettings(permissionData);
      setUsers(userData.users);
      setEvents(auditData.events);
      if (permissionData) {
        setMenuEdits(
          Object.fromEntries(
            permissionData.menus.map((menu) => [menu.code, { name: menu.name, sort_order: menu.sort_order, active: menu.active }]),
          ),
        );
      }
      setRoleEdits(Object.fromEntries(userData.users.map((user) => [user.id, user.role])));
      setScopeEdits(Object.fromEntries(userData.users.map((user) => [user.id, user.manager_id == null ? "" : String(user.manager_id)])));
    } catch (e) {
      if (!signal?.aborted && e.status !== 401) setError(e.message);
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal);
    return () => controller.abort();
  }, [canRead, actor.role, request]);

  async function saveMenu(menu) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await request(`/api/admin/menus/${encodeURIComponent(menu.code)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": token },
        body: JSON.stringify(menuEdits[menu.code]),
      });
      await onMenuChange();
      setNotice("메뉴 설정을 저장했습니다.");
      await load();
    } catch (e) {
      if (e.status === 401) onExpired();
      else setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  function changePermission(menuCode, field, value) {
    setSettings((current) => ({
      ...current,
      menus: current.menus.map((menu) =>
        menu.code === menuCode
          ? {
              ...menu,
              permissions: {
                ...menu.permissions,
                [selectedRole]: { ...menu.permissions[selectedRole], [field]: value },
              },
            }
          : menu,
      ),
    }));
  }

  async function savePermission(menu) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await request(
        `/api/admin/roles/${encodeURIComponent(selectedRole)}/menus/${encodeURIComponent(menu.code)}`,
        {
          method: "PUT",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": token },
          body: JSON.stringify(menu.permissions[selectedRole]),
        },
      );
      await onMenuChange();
      setNotice("역할 권한을 저장했습니다.");
      await load();
    } catch (e) {
      if (e.status === 401) onExpired();
      else setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function saveUserRole(user) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await request(`/api/admin/users/${user.id}/role`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": token },
        body: JSON.stringify({ role: roleEdits[user.id] }),
      });
      setNotice("회원 역할을 변경했습니다.");
      await load();
    } catch (e) {
      if (e.status === 401) onExpired();
      else setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function toggleUserActive(user) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await request(`/api/admin/users/${user.id}/active`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": token },
        body: JSON.stringify({ active: !user.active }),
      });
      setNotice("회원 계정 상태를 변경했습니다.");
      await load();
    } catch (e) {
      if (e.status === 401) onExpired();
      else setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function deleteMember(member) {
    if (!window.confirm(`${member.display_name} 회원을 삭제할까요?`)) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await request(`/api/admin/users/${member.id}`, {
        method: "DELETE",
        headers: { "X-CSRF-Token": token },
      });
      setNotice("회원 계정을 삭제했습니다.");
      await load();
    } catch (e) {
      if (e.status === 401) onExpired();
      else setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function saveUserScope(target) {
    const managerId = scopeEdits[target.id];
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await request(`/api/admin/users/${target.id}/scope`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": token },
        body: JSON.stringify({ manager_id: managerId === "" ? null : Number(managerId) }),
      });
      setNotice("회원의 위임 관리 범위를 저장했습니다.");
      await load();
    } catch (e) {
      if (e.status === 401) onExpired();
      else setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  const role = settings?.roles.find((item) => item.code === selectedRole);
  const filtered = filterMembers(users, filters);
  const canEdit = (item) => canUpdate && item.id !== actor.id &&
    (actor.role === "super_admin" || roleRank[item.role] > roleRank[actor.role]);

  async function openMember(item) {
    setBusy(true);
    setError("");
    try {
      setEditor({ member: await request(`/api/admin/users/${item.id}`) });
    } catch (e) {
      if (e.status !== 401) setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <section className="panel">
        <div className="sectionhead">
          <h1>{menu.name}</h1>
          {canRead && <button disabled={busy} onClick={() => { load(); onMenuChange(); }}>새로고침</button>}
        </div>
        {error && <p className="member-error" role="alert">{error}</p>}
        {notice && <p role="status">{notice}</p>}
        {canRead && loading && <p>불러오는 중입니다.</p>}
        {!canRead && <p>조회 권한이 없습니다.</p>}
        {!settingsScreen && canCreate && <button disabled={busy} onClick={() => setEditor({ creating: true })}>신규 사용자 등록</button>}
      </section>
      {editor && (editor.creating ? canCreate : canRead) &&
        <MemberEditor key={editor.member?.id ?? "new"} editor={editor} roles={roles} request={request} token={token}
          editable={editor.creating ? canCreate : canEdit(editor.member)}
          onClose={() => setEditor(null)}
          onSaved={(saved) => {
            if (editor.creating) setEditor(null);
            else setEditor({ member: { ...editor.member, ...saved } });
            setNotice(editor.creating ? "회원을 등록했습니다." : "회원 정보를 저장했습니다.");
            return load();
          }} />
      }
      {settingsScreen && canRead && settings && <>
      <section className="panel">
        <h2>메뉴 설정</h2>
        <div className="scroll">
          <table>
            <thead>
              <tr><th>메뉴 코드</th><th>메뉴 이름</th><th>순서</th><th>활성</th><th>저장</th></tr>
            </thead>
            <tbody>
              {settings.menus.map((menu) => (
                <tr key={menu.code}>
                  <td>{menu.code}</td>
                  <td>
                    <input
                      value={menuEdits[menu.code]?.name || ""}
                      onChange={(e) => setMenuEdits((old) => ({
                        ...old,
                        [menu.code]: { ...old[menu.code], name: e.target.value },
                      }))}
                    />
                  </td>
                  <td>
                    <input
                      type="number"
                      value={menuEdits[menu.code]?.sort_order ?? menu.sort_order}
                      onChange={(e) => setMenuEdits((old) => ({
                        ...old,
                        [menu.code]: { ...old[menu.code], sort_order: Number(e.target.value) },
                      }))}
                    />
                  </td>
                  <td>
                    <input
                      type="checkbox"
                      checked={menuEdits[menu.code]?.active ?? menu.active}
                      disabled={!canUpdate || menu.code === "admin_permissions"}
                      onChange={(e) => setMenuEdits((old) => ({
                        ...old,
                        [menu.code]: { ...old[menu.code], active: e.target.checked },
                      }))}
                    />
                  </td>
                  <td><button disabled={busy || !canUpdate} onClick={() => saveMenu(menu)}>저장</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel">
        <div className="sectionhead">
          <h2>역할별 실행 권한</h2>
          <select value={selectedRole} onChange={(e) => setSelectedRole(e.target.value)}>
            {settings.roles.map((item) => <option key={item.code} value={item.code}>{item.name}</option>)}
          </select>
        </div>
        <p>{role?.name}의 메뉴 접근권과 기능 실행권을 설정합니다.</p>
        <div className="scroll">
          <table>
            <thead>
              <tr><th>메뉴</th>{permissionLabels.map(([, label]) => <th key={label}>{label}</th>)}<th>저장</th></tr>
            </thead>
            <tbody>
              {settings.menus.map((menu) => (
                <tr key={menu.code}>
                  <td>{menu.name}</td>
                  {permissionLabels.map(([field, label]) => (
                    <td key={field}>
                      <input
                        type="checkbox"
                        aria-label={`${menu.name} ${label}`}
                        checked={Boolean(menu.permissions[selectedRole]?.[field])}
                        disabled={!canUpdate || (selectedRole === "super_admin" && menu.code === "admin_permissions" &&
                          ["can_access", "can_read", "can_update"].includes(field))}
                        onChange={(e) => changePermission(menu.code, field, e.target.checked)}
                      />
                    </td>
                  ))}
                  <td><button disabled={busy || !canUpdate} onClick={() => savePermission(menu)}>저장</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      </>}

      {!settingsScreen && canRead && <section className="panel">
        <h2>회원 목록</h2>
        <div className="listfilters">
          <label>아이디 또는 이름 <input type="search" value={filters.q}
            onChange={(e) => setFilters({ ...filters, q: e.target.value })} /></label>
          <label>역할 <select value={filters.role} onChange={(e) => setFilters({ ...filters, role: e.target.value })}>
            <option value="">전체 역할</option>
            {roles.map(({ code, name }) => <option key={code} value={code}>{name}</option>)}
          </select></label>
          <label>상태 <select value={filters.active} onChange={(e) => setFilters({ ...filters, active: e.target.value })}>
            <option value="">전체 상태</option>
            <option value="true">활성</option>
            <option value="false">비활성</option>
          </select></label>
        </div>
        {!loading && !filtered.length && !error && <p>조건에 맞는 회원이 없습니다.</p>}
        <div className="scroll">
          <table>
            <thead><tr><th>ID</th><th>아이디</th><th>표시 이름</th><th>역할</th><th>위임 관리자</th><th>상태</th><th>작업</th></tr></thead>
            <tbody>
              {filtered.map((item) => {
                const canEditTarget = canEdit(item);
                return (
                <tr key={item.id}>
                  <td>{item.id}</td>
                  <td>{item.login_id}</td>
                  <td>{item.display_name}</td>
                  <td>
                    <select disabled={!canEditTarget} value={roleEdits[item.id] || item.role} onChange={(e) => setRoleEdits((old) => ({ ...old, [item.id]: e.target.value }))}>
                      {roles
                        .filter((option) => actor.role === "super_admin" || option.code === item.role || roleRank[option.code] > roleRank[actor.role])
                        .map((option) => <option key={option.code} value={option.code}>{option.name}</option>)}
                    </select>
                  </td>
                  <td>
                    <select
                      aria-label={`${item.display_name} 위임 관리자`}
                      value={scopeEdits[item.id] ?? ""}
                      disabled={!canEditTarget || item.role === "super_admin" || (actor.role !== "super_admin" && item.id === actor.id)}
                      onChange={(e) => setScopeEdits((old) => ({ ...old, [item.id]: e.target.value }))}
                    >
                      {actor.role === "super_admin" && <option value="">최고관리자 전체 범위</option>}
                      {[
                        ...(actor.role !== "super_admin" ? [actor] : []),
                        ...users.filter((candidate) => (candidate.active || candidate.id === item.manager_id) && ["super_admin", "middle_admin", "admin"].includes(candidate.role)),
                      ]
                        .filter((candidate, index, candidates) => candidates.findIndex((other) => other.id === candidate.id) === index)
                        .filter((candidate) => candidate.id !== item.id && roleRank[candidate.role] < roleRank[roleEdits[item.id] || item.role])
                        .map((candidate) => (
                          <option key={candidate.id} value={candidate.id}>
                            {candidate.display_name} ({candidate.role}{candidate.active ? "" : ", 비활성"})
                          </option>
                        ))}
                    </select>
                  </td>
                  <td>{item.active ? "활성" : "비활성"}</td>
                  <td className="admin-row-actions">
                    <button disabled={busy} onClick={() => openMember(item)}>상세</button>
                    {canUpdate && <>
                    <button disabled={busy || !canEditTarget || roleEdits[item.id] === item.role} onClick={() => saveUserRole(item)}>역할 저장</button>
                    <button disabled={busy || !canEditTarget} onClick={() => toggleUserActive(item)}>{item.active ? "비활성화" : "활성화"}</button>
                    <button disabled={busy || !canEditTarget || (scopeEdits[item.id] ?? "") === (item.manager_id == null ? "" : String(item.manager_id))} onClick={() => saveUserScope(item)}>범위 저장</button>
                    <button disabled={busy || !canEditTarget} onClick={() => deleteMember(item)}>삭제</button>
                    </>}
                  </td>
                </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>}

      {settingsScreen && canRead && <section className="panel">
        <h2>최근 관리자 감사 이력</h2>
        <div className="scroll">
          <table>
            <thead><tr><th>처리 시각</th><th>작업자 ID</th><th>대상 회원 ID</th><th>작업</th><th>역할</th><th>메뉴</th><th>기능</th></tr></thead>
            <tbody>
              {events.map((event) => (
                <tr key={event.id}>
                  <td>{event.created_at}</td><td>{event.actor_id ?? "삭제된 회원"}</td>
                  <td>{event.target_user_id ?? "—"}</td><td>{event.action}</td>
                  <td>{event.target_role || "—"}</td><td>{event.menu_code || "—"}</td>
                  <td>{event.function_code || "—"}</td>
                </tr>
              ))}
              {!events.length && <tr><td colSpan="7">감사 이력이 없습니다.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>}
    </>
  );
}
