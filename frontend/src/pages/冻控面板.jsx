import React, { useCallback, useEffect, useRef, useState } from "react";
import { get, post } from "../api.js";

const 假票号 = "冻票-假解冻-0000";

/**
 * 枚举冻结控制台（总览台与枚举树页共用）。
 *
 * 互斥口径：冻灯状态只来自 /api/冻态总览 的服务端冻位+真票；写树结果只来自
 * 当次 /api/插 的响应。冻灯亮时写树必被闸成红拒（且有按票冻拒行）；
 * 冻灯灭后的写树才可能绿。任何冻拨动作都会清掉上一笔写结果，杜绝同屏假绿。
 */
export default function 冻控面板({ 单口 = "", 信号 = 0, onChanged }) {
  const [总, set总] = useState(null);
  const [err, setErr] = useState("");
  const [写果, set写果] = useState({});
  const [核证表, set核证表] = useState({});
  const [核证错, set核证错] = useState("");
  const [忙键, set忙键] = useState("");
  const 写序 = useRef(0);

  const load = useCallback(async () => {
    try {
      set总(await get("/api/冻态总览"));
    } catch (e) {
      setErr(String(e.message || e));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load, 信号]);

  // 轻轮询冻灯，保证跨页/脚本动作后灯态不失真；不触碰写结果。
  useEffect(() => {
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [load]);

  function 外部变更() {
    load();
    if (typeof onChanged === "function") onChanged();
  }

  async function 写树(口号) {
    setErr("");
    set核证错("");
    set忙键(`写:${口号}`);
    写序.current += 1;
    const 产品 = `界面写树-${写序.current}`;
    try {
      const r = await post("/api/插", { 口号, 产品, 类码: "08" });
      set写果((m) => ({
        ...m,
        [口号]: { ok: true, 文: `写结果绿 · 成 ${r.结点号}（${r.口号}）` },
      }));
    } catch (e) {
      set写果((m) => ({
        ...m,
        [口号]: { ok: false, 文: `写结果红 · 冻窗拒写：${String(e.message || e)}` },
      }));
    } finally {
      set忙键("");
      外部变更();
    }
  }

  async function 开冻(口号) {
    setErr("");
    set忙键(`开:${口号}`);
    try {
      await post("/api/冻结开冻", { 口号 });
      set写果((m) => ({ ...m, [口号]: null }));
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      set忙键("");
      外部变更();
    }
  }

  async function 解冻(口号, 票号) {
    setErr("");
    set忙键(`解:${口号}`);
    try {
      await post("/api/冻结解冻", { 口号, 冻票号: 票号 });
      set写果((m) => ({ ...m, [口号]: null }));
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      set忙键("");
      外部变更();
    }
  }

  async function 假票试解(口号) {
    setErr("");
    set忙键(`假:${口号}`);
    try {
      await post("/api/冻结解冻", { 口号, 冻票号: 假票号 });
      setErr("");
    } catch (e) {
      setErr(`假解冻票被拒（真冻灯不灭）：${String(e.message || e)}`);
    } finally {
      set忙键("");
      外部变更();
    }
  }

  async function 核一核(口号) {
    set核证错("");
    try {
      const d = await get(`/api/冻结核证?口号=${encodeURIComponent(口号)}`);
      set核证表((m) => ({ ...m, [口号]: d }));
    } catch (e) {
      set核证错(String(e.message || e));
    }
  }

  const 口行 = (总?.口 || []).filter((p) => !单口 || p.口号 === 单口);

  return (
    <section className="冻控" data-单口={单口 || "全部"}>
      <h3 className="冻控题">枚举冻结 · 冻窗控制台</h3>
      <p className="说明">
        故事线：点<b>冻拨钮·开冻</b>签发本口冻票、冻灯亮 → 点<b>写树</b> 必见红拒且插拔流水落按票可滤的冻拒行
        → 凭真票<b>解冻</b>灭灯 → 再<b>写树</b>见绿。假解冻票关不掉真冻灯；邻口冻票抬不了本口灯。
      </p>
      {err ? <p className="提示 错">{err}</p> : null}
      {核证错 ? <p className="提示 错">{核证错}</p> : null}
      <div className="冻行列">
        {口行.map((p) => {
          const 亮 = p.冻灯 === "亮";
          const 果 = 写果[p.口号];
          const 证 = 核证表[p.口号];
          return (
            <div className={`冻行 ${亮 ? "冻行亮" : ""}`} key={p.口号} data-口号={p.口号}>
              <div className="冻行头">
                <span className={`冻灯 ${亮 ? "亮" : "灭"}`} data-冻灯={p.冻灯}>
                  <i className="灯点" aria-hidden="true" />
                  冻灯{p.冻灯}
                </span>
                <b className="冻口名">{p.口号}</b>
                <span className="冻口注">{p.名} · 口态 {p.口态}</span>
                <span className="冻计数">树根 {p.树根数} · 本票冻拒 {p.冻拒数}</span>
              </div>

              <div className="冻票行">
                {亮 ? (
                  <code className="冻票号" title="本口当前真冻票（解冻须出示）">
                    冻票 {p.冻票号}
                  </code>
                ) : (
                  <code className="冻票号 空">无活冻票（冻窗未开）</code>
                )}
                <span className="互斥语">
                  冻灯与写结果互斥：{亮 ? "冻窗内写树只许红拒" : "冻窗已闭，写树可绿"}
                </span>
              </div>

              <div className="行钮 冻钮组">
                {!亮 ? (
                  <button
                    type="button"
                    className="冻拨钮"
                    data-动作="开冻"
                    disabled={忙键 === `开:${p.口号}`}
                    onClick={() => 开冻(p.口号)}
                    title="总览台冻拨钮：拨到开，签发本口冻票并点亮冻灯"
                  >
                    冻拨钮 · 开冻
                  </button>
                ) : (
                  <button
                    type="button"
                    className="冻拨钮 解"
                    data-动作="解冻"
                    disabled={忙键 === `解:${p.口号}`}
                    onClick={() => 解冻(p.口号, p.冻票号)}
                    title="凭本口当前真冻票解冻"
                  >
                    冻拨钮 · 解冻（凭真票）
                  </button>
                )}
                <button
                  type="button"
                  className="次"
                  data-动作="写树"
                  disabled={忙键 === `写:${p.口号}`}
                  onClick={() => 写树(p.口号)}
                >
                  写树（/api/插）
                </button>
                {亮 ? (
                  <button
                    type="button"
                    className="次 假票钮"
                    data-动作="假解冻"
                    disabled={忙键 === `假:${p.口号}`}
                    onClick={() => 假票试解(p.口号)}
                    title={`用假票 ${假票号} 试解，应被拒且冻灯不灭`}
                  >
                    假票试解
                  </button>
                ) : null}
                <button type="button" className="次" onClick={() => 核一核(p.口号)}>
                  核证冻态
                </button>
                <button type="button" className="次" onClick={load}>
                  刷新灯态
                </button>
              </div>

              {果 ? (
                <p className={`写果 ${果.ok ? "绿" : "红"}`} data-写结果={果.ok ? "绿" : "红"}>
                  <span className={果.ok ? "徽通" : "徽破"}>{果.文}</span>
                </p>
              ) : null}

              {证 ? (
                <div className="冻核" data-核证={证.全过 ? "全过" : "破"}>
                  <div className="冻核头">
                    <b>GET /api/冻结核证 · {p.口号}</b>
                    <span>
                      核证冻灯：
                      <span className={证.冻灯 === "亮" ? "徽破" : "徽通"}>{证.冻灯}</span>
                      {"　"}拒写有无：
                      <span className={证.拒写有无 ? "徽破" : "徽通"}>
                        {证.拒写有无 ? `有（${证.拒写行数} 行冻拒证）` : "无"}
                      </span>
                      {"　"}核对：
                      <span className={证.全过 ? "徽通" : "徽破"}>{证.全过 ? "全过" : "有破点"}</span>
                    </span>
                  </div>
                  <div className="冻核根">
                    树根列（{证.树根数}）：
                    {证.树根列.length ? (
                      <span className="树根片">
                        {证.树根列.map((n) => (
                          <em key={n.结点号} title={n.结点号}>
                            {n.名}（{n.类码摘要}）
                          </em>
                        ))}
                      </span>
                    ) : (
                      <span className="字淡">空</span>
                    )}
                  </div>
                  <ul className="核对点">
                    {证.核对点.map((k) => (
                      <li key={k.点} title={k.详情}>
                        <span className={k.过 ? "徽通" : "徽破"}>{k.过 ? "过" : "破"}</span>
                        <span className="点文">{k.点}</span>
                        <span className="点详情">{k.详情}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          );
        })}
      </div>
    </section>
  );
}
