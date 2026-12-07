import Member from "./Member.jsx";
import React, { useState, useEffect, useMemo } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";
const num = (n) => Number(n).toLocaleString("ko-KR");
const signed = (n) => (n > 0 ? "+" + num(n) : num(n));
function App({ menu, navigation, stationsAllowed, onNavigate, request }) {
  const [period, P] = useState("2026-06-01 07:00:00"),
    [region, R] = useState(""),
    [station, S] = useState(""),
    [meta, M] = useState({ periods: [], regions: [] }),
    [result, D] = useState(null),
    [error, E] = useState(""),
    [retry, T] = useState(0),
    [search, Q] = useState(""),
    [candidate, C] = useState(false),
    [sort, O] = useState("net_outflow_count"),
    [page, G] = useState(1),
    [selection, F] = useState(null),
    [a, A] = useState(0),
    [b, B] = useState(1);
  const detail = stationsAllowed && selection?.navigation === navigation ? selection.data : null;
  const view = detail ? "detail" : { dashboard: "dashboard", stations: "list", comparison: "compare" }[menu];
  const dataMenu = detail ? "stations" : menu;
  const endpoint = { dashboard: "/api/analysis", stations: "/api/stations", comparison: "/api/comparison" }[dataMenu];
  const canFilterStation = menu !== "dashboard" || stationsAllowed;
  const dataPath = endpoint && endpoint + "?" + new URLSearchParams({
    period_start: period, region, station: canFilterStation ? station : "",
  });
  const data = result && result.path === dataPath ? result.data : null;
  useEffect(() => {
    if (!dataMenu) return;
    const controller = new AbortController();
    request("/api/periods?" + new URLSearchParams({ menu: dataMenu }), { signal: controller.signal })
      .then((metadata) => {
        if (!controller.signal.aborted) M(metadata);
      })
      .catch((e) => {
        if (!controller.signal.aborted) E(e.message);
      });
    return () => controller.abort();
  }, [dataMenu, retry, request]);
  useEffect(() => {
    if (!dataPath) return;
    const controller = new AbortController();
    D(null);
    E("");
    request(dataPath, { signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted) D({ path: dataPath, data });
      })
      .catch((e) => {
        if (!controller.signal.aborted) E(e.message);
      });
    return () => controller.abort();
  }, [dataPath, retry, request]);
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
  const open = async (row) => {
    if (!stationsAllowed) return;
    try {
      const path = "/api/stations/" + encodeURIComponent(row.station_id) + "?" +
        new URLSearchParams({ period_start: period, region });
      F({ navigation, data: await request(path) });
    } catch (e) {
      E(e.message);
    }
  };
  const nav = (code) => {
    F(null);
    onNavigate(code);
  };
  const hours = data?.hours || [];
  const max = view === "dashboard" ? Math.max(1, ...hours.flatMap((h) => [h.checkout_count, h.return_count])) : 1;
  const Rank = stationsAllowed ? "button" : "div";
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
                {stationsAllowed ? (
                  <button className="link" onClick={() => open(r)}>{r.station_name}<small>{r.station_id}</small></button>
                ) : <span>{r.station_name}<small> {r.station_id}</small></span>}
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
  if (!menu) return null;
  return (
    <>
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
                if (view === "detail") nav("stations");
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
                if (view === "detail") nav("stations");
              }}
            >
              <option value="">전체 권역</option>
              {meta.regions.map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
          {canFilterStation && <label>
            대여소 ID
            <input
              value={station}
              onChange={(e) => {
                S(e.target.value);
                if (view === "detail") nav("stations");
              }}
              placeholder="전체 / 예: 01167"
            />
          </label>}
          <button
            onClick={() => {
              R("");
              S("");
              Q("");
              C(false);
              F(null);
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
        ) : !(data.has_data ?? data.stations?.length) ? (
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
                      <Rank className="rank" key={r.station_id} onClick={stationsAllowed ? () => open(r) : undefined}>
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
                      </Rank>
                    ))}
                  </section>
                </div>
                <section className="panel">
                  <div className="sectionhead">
                    <h2>재배치 점검 후보</h2>
                    {stationsAllowed && <button
                      onClick={() => {
                        C(true);
                        nav("stations");
                      }}
                    >
                      전체 후보 보기
                    </button>}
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
                <button onClick={() => nav("stations")}>목록으로 돌아가기</button>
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
