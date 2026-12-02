import React, { useState } from "react";
import { post } from "../api.js";
import TablePage from "./TablePage.jsx";

export default function 插拔流水() {
  const [key, setKey] = useState(0);
  const [票筛, set票筛] = useState("");
  const [结果筛, set结果筛] = useState("冻拒");
  const [应用票, set应用票] = useState("");
  const [应用结果, set应用结果] = useState("冻拒");

  const q = new URLSearchParams();
  if (应用票.trim()) q.set("冻票号", 应用票.trim());
  if (应用结果) q.set("结果", 应用结果);
  const path = `/api/插拔流水${q.toString() ? `?${q.toString()}` : ""}`;

  return (
    <section>
      <h2 className="块题">插拔流水</h2>
      <p className="说明">
        插/拔/冻拨事件。枚举冻结的冻拒行在此落账，带<b>冻票号</b>与错码，可按冻票过滤成证。
        默认只看「冻拒」样张；清空结果筛选可看全量轨迹。
      </p>
      <div className="行钮 滤行">
        <input
          className="滤入"
          value={票筛}
          placeholder="按冻票号过滤，如 冻票-xxxxxxxxxx"
          onChange={(e) => set票筛(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              set应用票(票筛);
              set应用结果(结果筛);
            }
          }}
        />
        <select
          className="滤选"
          value={结果筛}
          onChange={(e) => set结果筛(e.target.value)}
          aria-label="按结果过滤"
        >
          <option value="冻拒">结果=冻拒（冻拒证）</option>
          <option value="">全部结果</option>
          <option value="拒">结果=拒（同口/忙拔）</option>
          <option value="成">结果=成</option>
          <option value="开">结果=开（冻拨）</option>
          <option value="解">结果=解（冻拨）</option>
          <option value="假解冻拒">结果=假解冻拒</option>
        </select>
        <button
          type="button"
          onClick={() => {
            set应用票(票筛);
            set应用结果(结果筛);
          }}
        >
          按票过滤
        </button>
        <button
          type="button"
          className="次"
          onClick={() => {
            set票筛("");
            set结果筛("");
            set应用票("");
            set应用结果("");
          }}
        >
          清空过滤
        </button>
      </div>
      <TablePage key={`${key}-${path}`} title="" desc="" path={path} />
      <div className="行钮" style={{ marginTop: "0.8rem" }}>
        <button
          type="button"
          onClick={async () => {
            try {
              await post("/api/拔", { 口号: "口甲" });
            } catch (_) {
              /* 忙点热拔预期失败 */
            }
            setKey((k) => k + 1);
          }}
        >
          热拔口甲
        </button>
      </div>
    </section>
  );
}
