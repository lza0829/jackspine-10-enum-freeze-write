import React, { useState } from "react";
import TablePage from "./TablePage.jsx";
import 冻控面板 from "./冻控面板.jsx";

export default function 枚举树() {
  const [树tick, set树tick] = useState(0);

  return (
    <section>
      <h2 className="块题">枚举树</h2>
      <p className="说明">
        插上后按描述符长出的结点树。本页冻灯与写结果互斥：口甲冻灯亮时写树只出红拒，
        冻灯灭后写树才绿；冻拒行带冻票号，可在插拔流水页按票过滤。
      </p>
      <冻控面板 单口="口甲" onChanged={() => set树tick((t) => t + 1)} />
      <TablePage
        title="树根表"
        desc="冻控面板每次写树/冻拨后自动刷新本表。"
        path="/api/枚举树"
        tick={树tick}
      />
    </section>
  );
}
