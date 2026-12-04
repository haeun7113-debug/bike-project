import React, { useEffect, useState } from "react";

const permissionLabels = [
  ["can_access", "메뉴 접근"],
  ["can_read", "조회"],
  ["can_create", "등록"],
  ["can_update", "수정"],
  ["can_download", "다운로드"],
  ["can_apply_file", "파일 반영"],
];

const roleRank = { super_admin: 0, middle_admin: 1, admin: 2, user: 3 };

export default function Admin({ request, token, user: actor, onExpired }) {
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

  async function load() {
    setLoading(true);
    setError("");
    try {
      const [userData, permissionData, auditData] = await Promise.all([
        request("/api/admin/users/scoped"),
        actor.role === "super_admin" ? request("/api/admin/settings") : Promise.resolve(null),
        actor.role === "super_admin" ? request("/api/admin/audit") : Promise.resolve({ events: [] }),
      ]);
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
      if (e.status === 401) onExpired();
      else setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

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

  if (actor.role === "super_admin" && !settings) {
    return (
      <section className="panel">
        {error || "관리자 설정을 불러오는 중입니다."}
        {error && <button onClick={load}>다시 시도</button>}
      </section>
    );
  }

  const role = settings?.roles.find((item) => item.code === selectedRole);
  return (
    <>
      {actor.role === "super_admin" && <>
      <section className="panel">
        <div className="sectionhead">
          <h1>권한·메뉴 관리</h1>
          <button disabled={busy} onClick={load}>새로고침</button>
        </div>
        {error && <p className="member-error" role="alert">{error}</p>}
        {notice && <p role="status">{notice}</p>}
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
                      disabled={menu.code === "admin_permissions"}
                      onChange={(e) => setMenuEdits((old) => ({
                        ...old,
                        [menu.code]: { ...old[menu.code], active: e.target.checked },
                      }))}
                    />
                  </td>
                  <td><button disabled={busy} onClick={() => saveMenu(menu)}>저장</button></td>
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
                        disabled={selectedRole === "super_admin" && menu.code === "admin_permissions" && field === "can_access"}
                        onChange={(e) => changePermission(menu.code, field, e.target.checked)}
                      />
                    </td>
                  ))}
                  <td><button disabled={busy} onClick={() => savePermission(menu)}>저장</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      </>}

      <section className="panel">
        {actor.role !== "super_admin" && <h1>위임 회원 관리</h1>}
        <h2>회원 역할 및 위임 범위</h2>
        {error && <p className="member-error" role="alert">{error}</p>}
        {notice && <p role="status">{notice}</p>}
        {loading && <p>회원 목록을 불러오는 중입니다.</p>}
        {!loading && !users.length && !error && <p>관리 대상 회원이 없습니다.</p>}
        <p>역할을 배정하면 변경 작업자 아래에 회원의 관리 범위를 저장합니다.</p>
        <div className="scroll">
          <table>
            <thead><tr><th>ID</th><th>아이디</th><th>표시 이름</th><th>역할</th><th>위임 관리자</th><th>상태</th><th>작업</th></tr></thead>
            <tbody>
              {users.map((item) => {
                const canEditTarget = item.id !== actor.id && (actor.role === "super_admin" || roleRank[item.role] > roleRank[actor.role]);
                return (
                <tr key={item.id}>
                  <td>{item.id}</td>
                  <td>{item.login_id}</td>
                  <td>{item.display_name}</td>
                  <td>
                    <select disabled={!canEditTarget} value={roleEdits[item.id] || item.role} onChange={(e) => setRoleEdits((old) => ({ ...old, [item.id]: e.target.value }))}>
                      {(settings?.roles || [
                        { code: "super_admin", name: "최고관리자" },
                        { code: "middle_admin", name: "중간관리자" },
                        { code: "admin", name: "일반 관리자" },
                        { code: "user", name: "사용자" },
                      ])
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
                    <button disabled={busy || !canEditTarget || roleEdits[item.id] === item.role} onClick={() => saveUserRole(item)}>역할 저장</button>
                    <button disabled={busy || !canEditTarget} onClick={() => toggleUserActive(item)}>{item.active ? "비활성화" : "활성화"}</button>
                    <button disabled={busy || !canEditTarget || (scopeEdits[item.id] ?? "") === (item.manager_id == null ? "" : String(item.manager_id))} onClick={() => saveUserScope(item)}>범위 저장</button>
                    <button disabled={busy || !canEditTarget} onClick={() => deleteMember(item)}>삭제</button>
                  </td>
                </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {actor.role === "super_admin" && <section className="panel">
        <h2>최근 권한 변경 이력</h2>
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
              {!events.length && <tr><td colSpan="7">권한 변경 이력이 없습니다.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>}
    </>
  );
}
