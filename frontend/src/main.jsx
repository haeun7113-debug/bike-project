import Member from "./Member.jsx";
import React, { useState, useEffect, useMemo } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";
const api = import.meta.env.VITE_API_URL || "http://localhost:8000";
const num = (n) => Number(n).toLocaleString("ko-KR");
const signed = (n) => (n > 0 ? "+" + num(n) : num(n));
function App({ user, onLogin, onProfile, onAdmin, onLogout, homeRequest }) {
  const [view, V] = useState("dashboard"),
    [period, P] = useState("2026-06-01 07:00:00"),
    [region, R] = useState(""),
    [station, S] = useState(""),
    [meta, M] = useState({ periods: [], regions: [] }),
    [data, D] = useState(null),
    [error, E] = useState(""),
    [retry, T] = useState(0),
    [search, Q] = useState(""),
    [candidate, C] = useState(false),
    [sort, O] = useState("net_outflow_count"),
    [page, G] = useState(1),
    [detail, F] = useState(null),
    [a, A] = useState(0),
    [b, B] = useState(1);
  useEffect(() => {
    if (homeRequest > 0) {
      V("dashboard");
      F(null);
    }
  }, [homeRequest]);
  useEffect(() => {
    fetch(api + "/api/periods", { credentials: "include" })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then(M)
      .catch(() => E("데이터를 불러오지 못했습니다"));
  }, [retry]);
  useEffect(() => {
    let abort = new AbortController();
    D(null);
    E("");
    fetch(api + "/api/analysis?" + new URLSearchParams({ period_start: period, region, station }), {
      signal: abort.signal,
      credentials: "include",
    })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then(D)
      .catch((e) => {
        if (e.name !== "AbortError") E("데이터를 불러오지 못했습니다");
      });
    return () => abort.abort();
  }, [period, region, station, retry]);
  useEffect(() => G(1), [period, region, station, search, candidate, sort]);
  const rows = useMemo(
    () =>
      (data?.stations || [])
        .filter(
          (r) => (!candidate || r.net_outflow_count >= 10) && `${r.station_name} ${r.station_id}`.includes(search),
        )
        .sort((x, y) => y[sort] - x[sort] || String(x.station_id).localeCompare(String(y.station_id))),
    [data, candidate, search, sort],
  );
  const open = async (r) => {
    try {
      const res = await fetch(
        api +
          "/api/stations/" +
          encodeURIComponent(r.station_id) +
          "?" +
          new URLSearchParams({ period_start: period, region }),
        { credentials: "include" },
      );
      if (!res.ok) throw Error();
      F(await res.json());
      V("detail");
    } catch {
      E("상세 데이터를 불러오지 못했습니다");
    }
  };
  const nav = (v) => {
    V(v);
    F(null);
  };
  const hours = data?.hours || [];
  const max = Math.max(1, ...hours.flatMap((h) => [h.checkout_count, h.return_count]));
  const top = (data?.stations || []).slice(0, 10);
  const table = (items) => (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            <th>대여소</th>
            <th>권역</th>
            <th>용량</th>
            <th>대여</th>
            <th>반납</th>
            <th>순유출</th>
            <th>점검 후보</th>
          </tr>
        </thead>
        <tbody>
          {items.map((r) => (
            <tr key={r.station_id}>
              <td>
                <button className="link" onClick={() => open(r)}>
                  {r.station_name}
                  <small>{r.station_id}</small>
                </button>
              </td>
              <td>{r.region_name}</td>
              <td>{num(r.capacity)}</td>
              <td>{num(r.checkout_count)}</td>
              <td>{num(r.return_count)}</td>
              <td className={r.net_outflow_count >= 10 ? "positive" : ""}>{signed(r.net_outflow_count)}</td>
              <td>{r.net_outflow_count >= 10 ? <span className="tag">점검 대상</span> : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {!items.length && <p className="empty">조건에 맞는 데이터가 없습니다</p>}
    </div>
  );
  return (
    <>
      <header>
        <button className="brand brand-home" type="button" onClick={() => nav("dashboard")} aria-label="메인 대시보드로 이동">
          <img src="/edu.png" alt="EDU" />
          <strong>공공자전거 재배치</strong>
        </button>
        <div className="header-links">
          <nav>
            {[
              ["dashboard", "대시보드"],
              ["list", "대여소 조회"],
              ["compare", "기간 비교"],
            ].map(([v, t]) => (
              <button key={v} className={view === v ? "active" : ""} onClick={() => nav(v)}>
                {t}
              </button>
            ))}
          </nav>
          <div className="account-actions">
            {user ? (
              <>
                <span>{user.display_name}님</span>
                <button onClick={onProfile}>내 정보</button>
                {["super_admin", "middle_admin", "admin"].includes(user.role) && <button onClick={onAdmin}>{user.role === "super_admin" ? "관리자 설정" : "회원 관리"}</button>}
                <button onClick={onLogout}>로그아웃</button>
              </>
            ) : (
              <button onClick={onLogin}>로그인</button>
            )}
          </div>
        </div>
      </header>
      <main>
        <section className="hero">
          <div>
            <span className="eyebrow">BIKE OPERATIONS / SEOUL</span>
            <h1>
              {
                {
                  dashboard: "출근 시간 운영 현황",
                  list: "대여소별 운영 현황",
                  compare: "시간대별 순유출 비교",
                  detail: "대여소 상세",
                }[view]
              }
            </h1>
            <p>대여·반납 흐름을 분석하여 재배치 점검 우선순위를 확인합니다.</p>
          </div>
          <svg viewBox="0 0 200 100" className="bike" aria-label="자전거 일러스트" role="img">
            <g fill="none" stroke="currentColor" strokeWidth="5" strokeLinejoin="round" strokeLinecap="round">
              <circle cx="45" cy="69" r="27" />
              <circle cx="155" cy="69" r="27" />
              <path d="M45 69 L79 24 L110 69 Z M79 24 L139 24 L110 69 L155 69 L139 24 L133 10 L151 10 M67 24 H88" />
            </g>
          </svg>
        </section>
        <section className="filters">
          <label>
            기준 기간 시작
            <select
              value={period}
              onChange={(e) => {
                P(e.target.value);
                if (view === "detail") nav("list");
              }}
            >
              {[...new Set([period, ...meta.periods])].sort().map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
          <label>
            권역
            <select
              value={region}
              onChange={(e) => {
                R(e.target.value);
                S("");
                if (view === "detail") nav("list");
              }}
            >
              <option value="">전체 권역</option>
              {meta.regions.map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
          <label>
            대여소 ID
            <input
              value={station}
              onChange={(e) => {
                S(e.target.value);
                if (view === "detail") nav("list");
              }}
              placeholder="전체 / 예: 01167"
            />
          </label>
          <button
            onClick={() => {
              R("");
              S("");
              Q("");
              C(false);
              nav("dashboard");
            }}
          >
            초기화
          </button>
        </section>
        <p className="meta">
          기준 기간: {period} ~ {data?.period_end || "—"} (KST) · 업로드 시각: 미반영 (개발용 데이터) · 단위: 건
        </p>
        {error ? (
          <section className="panel">
            {error} <button onClick={() => T(retry + 1)}>다시 시도</button>
          </section>
        ) : !data ? (
          <p className="empty">불러오는 중…</p>
        ) : !data.available ? (
          <p className="empty">반영된 결과가 없습니다</p>
        ) : !data.stations.length ? (
          <p className="empty">조건에 맞는 데이터가 없습니다</p>
        ) : (
          <>
            {view === "dashboard" && (
              <>
                <div className="kpis">
                  <article className="panel">
                    <span>출근 시간 순유출</span>
                    <h2>
                      {signed(data.net_outflow_count)} <small>건</small>
                    </h2>
                    <p>대여 − 반납</p>
                  </article>
                  <article className="panel">
                    <span>출근 시간 대여</span>
                    <h2>
                      {num(data.checkout_count)} <small>건</small>
                    </h2>
                    <p>선택 기간의 총 대여 건수</p>
                  </article>
                </div>
                <div className="charts">
                  <section className="panel">
                    <h2>시간대별 대여·반납</h2>
                    <p className="legend">
                      <i /> 대여 <i /> 반납
                    </p>
                    {hours.map((h) => (
                      <div className="hour" key={h.hour_start}>
                        <b>{h.hour_start.slice(11, 16)}</b>
                        <div>
                          <div className="bar checkout" style={{ width: (100 * h.checkout_count) / max + "%" }} />
                          <small>{num(h.checkout_count)}</small>
                          <div className="bar returns" style={{ width: (100 * h.return_count) / max + "%" }} />
                          <small>{num(h.return_count)}</small>
                        </div>
                      </div>
                    ))}
                  </section>
                  <section className="panel">
                    <h2>순유출 상위 10개 대여소</h2>
                    {top.map((r) => (
                      <button className="rank" key={r.station_id} onClick={() => open(r)}>
                        <span>{r.station_name}</span>
                        <span className="track">
                          <i
                            style={{
                              width:
                                (Math.abs(r.net_outflow_count) /
                                  Math.max(1, ...top.map((x) => Math.abs(x.net_outflow_count)))) *
                                  100 +
                                "%",
                            }}
                          />
                        </span>
                        <b>{signed(r.net_outflow_count)}</b>
                      </button>
                    ))}
                  </section>
                </div>
                <section className="panel">
                  <div className="sectionhead">
                    <h2>재배치 점검 후보</h2>
                    <button
                      onClick={() => {
                        C(true);
                        nav("list");
                      }}
                    >
                      전체 후보 보기
                    </button>
                  </div>
                  {table(data.stations.filter((r) => r.net_outflow_count >= 10).slice(0, 5))}
                </section>
              </>
            )}
            {view === "list" && (
              <section className="panel">
                <div className="sectionhead">
                  <h2>대여소 목록</h2>
                  <span>{num(rows.length)}개 대여소</span>
                </div>
                <div className="listfilters">
                  <input placeholder="대여소 이름 또는 ID 검색" value={search} onChange={(e) => Q(e.target.value)} />
                  <label>
                    <input type="checkbox" checked={candidate} onChange={(e) => C(e.target.checked)} /> 재배치 점검
                    후보만 보기 (+10건 이상)
                  </label>
                  <select value={sort} onChange={(e) => O(e.target.value)}>
                    <option value="net_outflow_count">순유출 높은 순</option>
                    <option value="checkout_count">대여 높은 순</option>
                    <option value="return_count">반납 높은 순</option>
                    <option value="capacity">용량 높은 순</option>
                  </select>
                </div>
                {table(rows.slice((page - 1) * 15, page * 15))}
                <div className="pagination">
                  <button disabled={page === 1} onClick={() => G(page - 1)}>
                    이전
                  </button>
                  <span>
                    {page} / {Math.max(1, Math.ceil(rows.length / 15))}
                  </span>
                  <button disabled={page >= Math.ceil(rows.length / 15)} onClick={() => G(page + 1)}>
                    다음
                  </button>
                </div>
              </section>
            )}
            {view === "compare" && (
              <section className="panel">
                <h2>순유출 건수 비교</h2>
                <p>동일한 권역·대여소 조건에서 1시간 단위로 비교합니다.</p>
                <div className="kpis">
                  {[
                    [a, A, "기준 시간대"],
                    [b, B, "비교 시간대"],
                  ].map(([v, set, label]) => (
                    <article key={label}>
                      <label>
                        {label}
                        <select value={v} onChange={(e) => set(+e.target.value)}>
                          {hours.map((h, i) => (
                            <option key={i} value={i}>
                              {h.hour_start.slice(11, 16)}
                            </option>
                          ))}
                        </select>
                      </label>
                      <h2>{hours[v] ? signed(hours[v].net_outflow_count) : "—"} 건</h2>
                    </article>
                  ))}
                </div>
                <h3>
                  차이 (비교 − 기준):{" "}
                  {hours[a] && hours[b] ? signed(hours[b].net_outflow_count - hours[a].net_outflow_count) : "—"} 건
                </h3>
              </section>
            )}
            {view === "detail" && detail && (
              <section className="panel">
                <button onClick={() => V("list")}>목록으로 돌아가기</button>
                <h2>{detail.station.station_name}</h2>
                <p>
                  {detail.station.station_id} · {detail.station.region_name} · 거치 용량 {detail.station.capacity}대
                </p>
                {table([detail.station])}
                <p>
                  {detail.station.net_outflow_count >= 10
                    ? "선정 사유: 선택 기간 순유출이 +10건 이상입니다."
                    : "선정 기준 미충족: 순유출 +10건 미만입니다."}
                </p>
                <h3>시간대별 집계</h3>
                {detail.hours.map((h) => (
                  <p key={h.hour_start}>
                    {h.hour_start.slice(11, 16)} · 대여 {h.checkout_count}건 · 반납 {h.return_count}건 · 순유출{" "}
                    {signed(h.net_outflow_count)}건
                  </p>
                ))}
              </section>
            )}
          </>
        )}
        <footer>교육용 실습 데이터 · 순유출은 실제 자전거 재고가 아닙니다.</footer>
      </main>
    </>
  );
}
createRoot(document.getElementById("root")).render(<Member Dashboard={App} />);
