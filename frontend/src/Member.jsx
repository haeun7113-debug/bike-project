import React, { useState, useEffect, useCallback, useRef } from "react";
import Admin from "./Admin.jsx";
import { analysisMenuCodes, allowedMenus, validateNewPassword } from "./access.js";
const base = import.meta.env.VITE_API_URL || "http://localhost:8000";
export async function request(path, options = {}) {
  const res = await fetch(base + path, { ...options, credentials: "include" });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw Object.assign(new Error(body.message || "요청에 실패했습니다."), { status: res.status, field: body.field });
  }
  return res.json();
}
const fields = {
  login_id: ["아이디", "text"],
  display_name: ["표시 이름", "text"],
  email: ["이메일", "email"],
  phone: ["휴대전화 번호 (선택)", "tel"],
  password: ["비밀번호", "password"],
  password_confirm: ["비밀번호 확인", "password"],
  current_password: ["현재 비밀번호", "password"],
  new_password: ["새 비밀번호", "password"],
};
export default function Member({ Dashboard }) {
  const [user, setUser] = useState(null),
    [mode, setMode] = useState("dashboard"),
    [token, setToken] = useState(""),
    [ready, setReady] = useState(false),
    [menuData, setMenuData] = useState(null),
    [menuError, setMenuError] = useState(""),
    [selectedMenu, setSelectedMenu] = useState("dashboard"),
    [navigation, setNavigation] = useState(0),
    [form, setForm] = useState({}),
    [error, setError] = useState(""),
    [field, setField] = useState(""),
    [notice, setNotice] = useState(""),
    [busy, setBusy] = useState(false);
  const switchMode = (next, u = user) => {
    setMode(next);
    setError("");
    setField("");
    setNotice("");
    setForm(next === "profile" ? { display_name: u.display_name, email: u.email, phone: u.phone || "" } : {});
  };
  const menuRequest = useRef(0);
  const expired = useCallback(() => {
    ++menuRequest.current;
    setUser(null);
    setToken("");
    setMenuData(null);
    setMode("login");
    setForm({});
    setField("");
    setNotice("");
    setError("다시 로그인해 주세요.");
  }, []);
  const loadMenus = useCallback(async () => {
    const version = ++menuRequest.current;
    try {
      const data = await request("/api/menus");
      if (version !== menuRequest.current) return;
      setMenuData(data);
      setMenuError("");
    } catch (e) {
      if (version !== menuRequest.current) return;
      if (e.status === 401) expired();
      else setMenuError(e.message);
    }
  }, [expired]);
  const permissionRequest = useCallback(async (path, options) => {
    try {
      return await request(path, options);
    } catch (e) {
      if (e.status === 403) void loadMenus();
      if (e.status === 401) expired();
      throw e;
    }
  }, [loadMenus, expired]);
  useEffect(() => {
    let live = true;
    (async () => {
      try {
        const u = await request("/api/auth/me");
        const c = await request("/api/auth/csrf");
        if (live) {
          setUser(u);
          setToken(c.csrf_token);
        }
      } catch {}
      finally {
        if (live) setReady(true);
      }
    })();
    return () => {
      live = false;
    };
  }, []);
  const userId = user?.id;
  useEffect(() => {
    if (!ready) return;
    void loadMenus();
    window.addEventListener("focus", loadMenus);
    return () => {
      ++menuRequest.current;
      window.removeEventListener("focus", loadMenus);
    };
  }, [ready, userId, loadMenus]);
  const menus = allowedMenus(menuData?.menus || []);
  const analysisMenus = menus.filter((menu) => analysisMenuCodes.includes(menu.code) && menu.can_read);
  const analysis = analysisMenus.find((menu) => menu.code === selectedMenu) ||
    analysisMenus.find((menu) => menu.code === "dashboard") || analysisMenus[0];
  const admin = menus.find((menu) => menu.code === mode && menu.code.startsWith("admin_"));
  const actor = user && { ...user, role: menuData?.role || user.role };
  const navigate = (code) => {
    if (code.startsWith("admin_")) {
      switchMode(code);
    } else {
      setSelectedMenu(code);
      setNavigation((value) => value + 1);
      switchMode("dashboard");
    }
    void loadMenus();
  };
  const goHome = () => navigate("dashboard");
  const names =
    mode === "register"
      ? ["login_id", "display_name", "email", "phone", "password", "password_confirm"]
      : mode === "profile"
        ? ["display_name", "email", "phone"]
        : mode === "password"
          ? ["current_password", "new_password", "password_confirm"]
        : mode === "login"
          ? ["login_id", "password"]
          : [];
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setField("");
    setNotice("");
    try {
      const routes = {
        login: ["/login", "POST"],
        register: ["/register", "POST"],
        profile: ["/me", "PATCH"],
        password: ["/password", "POST"],
      };
      const [path, method] = routes[mode];
      const headers = { "Content-Type": "application/json" };
      if (user) headers["X-CSRF-Token"] = token;
      const body = Object.fromEntries(names.map((k) => [k, form[k] || ""]));
      const passwordField = mode === "register" ? "password" : mode === "password" ? "new_password" : null;
      if (passwordField) validateNewPassword(body[passwordField], body.password_confirm, passwordField);
      const result = await request("/api/auth" + path, { method, headers, body: JSON.stringify(body) });
      if (mode === "login") {
        const c = await request("/api/auth/csrf");
        ++menuRequest.current;
        setMenuData(null);
        setToken(c.csrf_token);
        setUser(result);
        setSelectedMenu("dashboard");
        setNavigation((value) => value + 1);
        switchMode("dashboard", result);
      } else if (mode === "register") {
        switchMode("login");
        setNotice("회원가입 완료. 로그인해 주세요.");
      } else if (mode === "profile") {
        setUser(result);
        switchMode("profile", result);
        setNotice("저장했습니다.");
      } else {
        switchMode("profile");
        setNotice("비밀번호를 변경했습니다.");
      }
    } catch (e) {
      if (user && e.status === 401) {
        expired();
      } else {
        setError(e.message);
        setField(e.field || "");
        setForm((old) => Object.fromEntries(Object.entries(old).filter(([k]) => !k.includes("password"))));
      }
    } finally {
      setBusy(false);
    }
  }
  async function logout() {
    setBusy(true);
    try {
      await request("/api/auth/logout", { method: "POST", headers: { "X-CSRF-Token": token } });
      ++menuRequest.current;
      setMenuData(null);
      setUser(null);
      setToken("");
      setSelectedMenu("dashboard");
      setNavigation((value) => value + 1);
      switchMode("dashboard");
    } catch (e) {
      if (e.status === 401) expired();
      else setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  const adminMode = mode.startsWith("admin_");
  return (
    <>
      <header>
        <button className="brand brand-home" type="button" onClick={goHome} aria-label="메인 대시보드로 이동">
          <img src="/edu.png" alt="EDU" />
          <strong>공공자전거 재배치</strong>
        </button>
        <div className="header-links">
          <nav aria-label="? ??">
            {menus.map((menu) => (
              <button
                key={menu.code}
                className={(mode === "dashboard" ? analysis?.code : mode) === menu.code ? "active" : ""}
                disabled={analysisMenuCodes.includes(menu.code) && !menu.can_read}
                onClick={() => navigate(menu.code)}
              >
                {menu.name}
              </button>
            ))}
          </nav>
          <div className="account-actions">
            {user ? (
              <>
                <span>{user.display_name}?</span>
                <button onClick={() => switchMode("profile")}>? ??</button>
                <button disabled={busy} onClick={logout}>로그아웃</button>
              </>
            ) : ready && <button onClick={() => switchMode("login")}>로그인</button>}
          </div>
        </div>
      </header>
      <div hidden={mode !== "dashboard"}>
        <Dashboard
          menu={analysis?.code}
          navigation={navigation}
          stationsAllowed={analysisMenus.some((menu) => menu.code === "stations")}
          onNavigate={navigate}
          request={permissionRequest}
        />
        {!analysis && <main><p className="panel">
          {menuError || (menuData ? "조회할 수 있는 분석 메뉴가 없습니다." : "메뉴를 불러오는 중입니다.")}
          {menuError && <button onClick={loadMenus}>주 메뉴</button>}
        </p></main>}
      </div>
      {mode !== "dashboard" && (
          <main>
            {adminMode ? (
              admin && actor ? (
                <Admin key={admin.code} request={permissionRequest} token={token} user={actor}
                  menu={admin} onExpired={expired} onMenuChange={loadMenus} />
              ) : <p className="panel" role="alert">메뉴 또는 기능 권한이 없습니다.</p>
            ) : (
              <section className="panel member-panel">
              <h1>{{ login: "로그인", register: "회원가입", profile: "내 회원 정보", password: "비밀번호 변경" }[mode]}</h1>
              {mode === "profile" && user && (
                <dl>
                  <dt>아이디</dt>
                  <dd>{user.login_id}</dd>
                  <dt>역할</dt>
                  <dd>{user.role === "user" ? "사용자" : user.role}</dd>
                  <dt>계정 상태</dt>
                  <dd>{user.active ? "활성" : "비활성"}</dd>
                  <dt>가입일</dt>
                  <dd>{user.created_at}</dd>
                  <dt>등록 경로</dt>
                  <dd>{user.registration_source === "self" ? "직접 가입" : user.registration_source}</dd>
                </dl>
              )}
              <form onSubmit={submit}>
                {names.map((k) => (
                  <label key={k}>
                    {fields[k][0]}
                    <input
                      type={fields[k][1]}
                      value={form[k] || ""}
                      required={k !== "phone"}
                      autoComplete={
                        k === "login_id"
                          ? "username"
                          : k === "current_password" || (k === "password" && mode === "login")
                            ? "current-password"
                            : k.includes("password")
                              ? "new-password"
                              : undefined
                      }
                      onChange={(e) => setForm({ ...form, [k]: e.target.value })}
                    />
                    {(k === "new_password" || (mode === "register" && k === "password")) &&
                      <small>12~128자</small>}
                    {field === k && <small className="member-error">{error}</small>}
                  </label>
                ))}
                {error && !field && (
                  <p role="alert" className="member-error">
                    {error}
                  </p>
                )}
                {error && field && !names.includes(field) && (
                  <p role="alert" className="member-error">
                    {error}
                  </p>
                )}
                {notice && <p role="status">{notice}</p>}
                <button disabled={busy} type="submit">
                  {mode === "login" ? "로그인" : mode === "register" ? "가입하기" : "저장"}
                </button>
              </form>
              <div className="member-actions">
                {mode === "login" && <button onClick={() => switchMode("register")}>회원가입</button>}
                {mode === "register" && <button onClick={() => switchMode("login")}>로그인으로 돌아가기</button>}
                {mode === "profile" && (
                  <>
                    <button onClick={() => switchMode("profile")}>수정 취소</button>
                    <button onClick={() => switchMode("password")}>비밀번호 변경</button>
                  </>
                )}
                {mode === "password" && <button onClick={() => switchMode("profile")}>취소</button>}
              </div>
              </section>
            )}
          </main>
      )}
    </>
  );
}
