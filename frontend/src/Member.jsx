import React, { useState, useEffect } from "react";
import Admin from "./Admin.jsx";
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
    [homeRequest, setHomeRequest] = useState(0),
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
  const goHome = () => {
    setHomeRequest((value) => value + 1);
    switchMode("dashboard");
  };
  const expired = () => {
    setUser(null);
    setToken("");
    switchMode("login");
    setError("다시 로그인해 주세요.");
  };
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
    })();
    return () => {
      live = false;
    };
  }, []);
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
      const result = await request("/api/auth" + path, { method, headers, body: JSON.stringify(body) });
      if (mode === "login") {
        const c = await request("/api/auth/csrf");
        setToken(c.csrf_token);
        setUser(result);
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
      setUser(null);
      setToken("");
      switchMode("dashboard");
    } catch (e) {
      if (e.status === 401) expired();
      else setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  const actions = user && (
    <div className="member-actions">
      {mode !== "profile" && (
        <>
          <span>{user.display_name}님</span>
          <button onClick={() => switchMode("profile")}>내 정보</button>
        </>
      )}
      {["super_admin", "middle_admin", "admin"].includes(user.role) && mode !== "admin" && (
        <button onClick={() => switchMode("admin")}>{user.role === "super_admin" ? "관리자 설정" : "회원 관리"}</button>
      )}
      <button onClick={goHome}>분석 화면</button>
      <button disabled={busy} onClick={logout}>
        로그아웃
      </button>
    </div>
  );
  return (
    <>
      <div hidden={mode !== "dashboard"}>
        <Dashboard
          user={user}
          onLogin={() => switchMode("login")}
          onProfile={() => switchMode("profile")}
          onAdmin={() => switchMode("admin")}
          onLogout={logout}
          homeRequest={homeRequest}
        />
      </div>
      {mode !== "dashboard" && (
        <>
          <header>
            <button className="brand brand-home" type="button" onClick={goHome} aria-label="메인 대시보드로 이동">
              <img src="/edu.png" alt="EDU" />
              <strong>공공자전거 재배치</strong>
            </button>
            {actions || <button onClick={goHome}>기존 화면으로 돌아가기</button>}
          </header>
          <main>
            {mode === "admin" ? (
              <Admin request={request} token={token} user={user} onExpired={expired} />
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
        </>
      )}
    </>
  );
}
