#!/usr/bin/env python3
"""冻写对撞.py —— 枚举冻结写的真双线程对撞脚本。

两条真实工作线程（冻拨手 / 写树手）在同一个 SQLite 库上对撞：

* 阶段一「握手对撞」：每轮用 Barrier + Event 对齐，冻拨手开冻口甲、
  写树手在冻窗内强写一棵，随后冻拨手凭真票解冻。每轮必出一笔冻拒证。
* 阶段二「无握手锤击」：冻拨手循环在 口甲/口乙/口丙 上开冻-解冻；
  写树手一边对同三口发起插树强写（与冻拨真实交错），一边向永不冻结的
  空端口池逐口写树（验证解冻间隙写树真绿）。

收口审计（任一不破才退出 0）：
  1. 两个线程都留下事件（真双线程）；
  2. 每笔冻拒异常恰对应一行 结果='冻拒'、带在册冻票号、错码为枚举值的流水；
  3. 每笔成功写树返回的 写时冻票 必为空，且树节点 写入冻票 全空；
  4. 对撞结束三个冻拨口都已解冻、冻灯灭；
  5. 握手轮保证至少 轮数 笔冻拒（对撞确实发生）。

用法：
  python3 冻写对撞.py [--轮数 20] [--锤次 40] [--数据目录 DIR]
退出码 0 = 对撞通过；1 = 发现破点。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

# 数据目录必须在 import app.db 之前定好；外部传入则尊重（pytest 子进程用）。
os.environ.setdefault("数据目录", tempfile.mkdtemp(prefix="jsp-duizhuang-"))
_BACKEND = Path(__file__).resolve().parent / "backend"
sys.path.insert(0, str(_BACKEND))

from app.db import 连接  # noqa: E402
from app import seed  # noqa: E402
from app.modules import 插脊枚举  # noqa: E402
from app.modules import 枚举冻结写 as 冻  # noqa: E402

_FIX料 = Path(__file__).resolve().parent / "fixtures" / "冻窗强写料.json"


def 读料() -> dict:
    try:
        return json.loads(_FIX料.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


class 对撞场:
    def __init__(self, 轮数: int, 锤次: int):
        self.轮数 = 轮数
        self.锤次 = 锤次
        self.事件: list[dict] = []
        self.事件锁 = threading.Lock()
        self.起栏 = threading.Barrier(2)
        self.冻成 = threading.Event()
        self.写毕 = threading.Event()
        self.破点: list[str] = []

    def 记(self, **kw) -> None:
        kw["ident"] = threading.get_ident()
        kw["线程"] = threading.current_thread().name
        with self.事件锁:
            self.事件.append(kw)

    # ---- 线程一：冻拨手 -------------------------------------------------
    def 冻拨手(self) -> None:
        self.记(类="线程上线", 角色="冻拨手")
        c = 连接()
        try:
            # 阶段一：握手轮，只对 口甲。
            for i in range(self.轮数):
                self.起栏.wait(timeout=15)
                票号 = ""
                try:
                    r = 冻.开冻(c, "口甲", 来源="冻写对撞")
                    票号 = r["冻票号"]
                    self.记(类="开冻", 轮=i, 票号=票号)
                    self.冻成.set()
                    if not self.写毕.wait(timeout=15):
                        self.破点.append(f"握手轮{i}: 写树手未在时限内完成强写")
                    冻.解冻(c, "口甲", 票号)
                    self.记(类="解冻", 轮=i, 票号=票号)
                except Exception as e:  # 拨线程任何异常都记破，不静默
                    self.破点.append(f"冻拨手握手轮{i}异常: {type(e).__name__}: {e}")
                    traceback.print_exc()
                    try:
                        if 票号:
                            冻.解冻(c, "口甲", 票号)
                    except Exception:
                        pass
                finally:
                    self.冻成.clear()
                    self.写毕.clear()
            # 阶段二：无握手锤击，三口轮换开冻/解冻，每轮必收。
            三口 = ["口甲", "口乙", "口丙"]
            for k in range(self.锤次):
                口 = 三口[k % 3]
                票号 = ""
                try:
                    r = 冻.开冻(c, 口, 来源="冻写对撞锤")
                    票号 = r["冻票号"]
                    self.记(类="锤开冻", 锤=k, 口号=口, 票号=票号)
                    # 不插入任何节拍等待：两条线程的锁竞争与 SQLite 写锁自然产生交错。
                except Exception as e:
                    self.破点.append(f"锤击开冻 {口}#{k} 异常: {e}")
                finally:
                    try:
                        if 票号:
                            冻.解冻(c, 口, 票号)
                            self.记(类="锤解冻", 锤=k, 口号=口, 票号=票号)
                    except Exception as e:
                        self.破点.append(f"锤击解冻 {口}#{k} 异常: {e}")
        finally:
            c.close()
            self.记(类="线程下线", 角色="冻拨手")

    # ---- 线程二：写树手 -------------------------------------------------
    def 写树手(self) -> None:
        self.记(类="线程上线", 角色="写树手")
        c = 连接()
        try:
            # 阶段一：握手轮，冻窗内强写口甲（必红）。
            for i in range(self.轮数):
                self.起栏.wait(timeout=15)
                if not self.冻成.wait(timeout=15):
                    self.破点.append(f"握手轮{i}: 未等到冻成事件")
                    continue
                try:
                    r = 插脊枚举.插(
                        c, "口甲", 厂商="对撞Vid", 产品=f"握手强写{i}", 类码="08"
                    )
                    self.记(类="绿", 轮=i, 入口="插", 结点号=r["结点号"], 写时冻票=r.get("写时冻票", ""))
                    self.破点.append(f"握手轮{i}: 冻窗内强写竟成功 结点={r['结点号']}")
                except 冻.冻写异常 as e:
                    self.记(类="红", 轮=i, 入口="插", 错码=e.错码, 票号=e.冻票号)
                except 插脊枚举.脊异常 as e:
                    self.记(类="他拒", 轮=i, 入口="插", 消息=str(e))
                    self.破点.append(f"握手轮{i}: 冻窗强写收到非冻拒异常: {e}")
                finally:
                    self.写毕.set()
            # 阶段二 A：对同三口无握手强插，与冻拨真实竞争。
            三口 = ["口甲", "口乙", "口丙"]
            for k in range(self.锤次):
                口 = 三口[k % 3]
                try:
                    r = 插脊枚举.插(
                        c, 口, 厂商="对撞Vid", 产品=f"同口锤写{k}", 类码="08"
                    )
                    self.记(类="绿", 锤=k, 口号=口, 入口="插",
                            结点号=r["结点号"], 写时冻票=r.get("写时冻票", ""))
                except 冻.冻写异常 as e:
                    self.记(类="红", 锤=k, 口号=口, 入口="插", 错码=e.错码, 票号=e.冻票号)
                except 插脊枚举.脊异常 as e:
                    self.记(类="他拒", 锤=k, 口号=口, 入口="插", 消息=str(e))
            # 阶段二 B：向永不冻结的空端口池逐口写树，每口一次，必绿。
            for j in range(self.锤次):
                口 = f"撞口{j:03d}"
                try:
                    r = 插脊枚举.插(
                        c, 口, 厂商="对撞池Vid", 产品=f"池树{j}", 类码="08"
                    )
                    self.记(类="池绿", 锤=j, 口号=口, 结点号=r["结点号"],
                            写时冻票=r.get("写时冻票", ""))
                except Exception as e:
                    self.记(类="池破", 锤=j, 口号=口, 消息=f"{type(e).__name__}: {e}")
                    self.破点.append(f"空端口池 {口} 写树失败: {e}")
        finally:
            c.close()
            self.记(类="线程下线", 角色="写树手")

    # ---- 收口审计 -------------------------------------------------------
    def 审计(self) -> dict:
        c = 连接()
        try:
            # 1) 两个线程都上线并留事件。
            线程名 = {e["线程"] for e in self.事件 if e.get("角色")}
            if 线程名 != {"冻拨手", "写树手"}:
                self.破点.append(f"工作线程不齐: {线程名}")
            上线ident = {e["ident"] for e in self.事件 if e.get("类") == "线程上线"}
            if len(上线ident) < 2:
                self.破点.append(f"真双线程证据不足: idents={上线ident}")

            # 2) 冻拒行逐行验票验码。
            冻拒行 = [dict(r) for r in c.execute(
                "SELECT * FROM 插拔流水 WHERE 结果='冻拒'"
            ).fetchall()]
            票册 = {r["冻票号"]: dict(r) for r in c.execute("SELECT * FROM 冻票册").fetchall()}
            for r in 冻拒行:
                if not r["冻票号"]:
                    self.破点.append(f"冻拒行 {r['流水号']} 无冻票号，不可按票过滤")
                    continue
                票 = 票册.get(r["冻票号"])
                if 票 is None:
                    self.破点.append(f"冻拒行 {r['流水号']} 的票 {r['冻票号']} 不在冻票册")
                elif 票["口号"] != r["口号"]:
                    self.破点.append(f"冻拒行 {r['流水号']} 票口不符: 行口={r['口号']} 票口={票['口号']}")
                if r["错码"] != 冻.冻错码.冻窗拒写.value:
                    self.破点.append(f"冻拒行 {r['流水号']} 错码非枚举: {r['错码']}")

            红事件 = [e for e in self.事件 if e.get("类") == "红"]
            if len(红事件) != len(冻拒行):
                self.破点.append(
                    f"冻拒异常笔数({len(红事件)})与冻拒行({len(冻拒行)})不一一对应"
                )
            for e in 红事件:
                if e.get("错码") != 冻.冻错码.冻窗拒写.value:
                    self.破点.append(f"红事件错码异常: {e.get('错码')}")
                if not e.get("票号"):
                    self.破点.append(f"红事件缺冻票号: {e}")

            # 3) 成功写树不得带冻票；树表无冻票写入痕。
            绿事件 = [e for e in self.事件 if e.get("类") in ("绿", "池绿")]
            for e in 绿事件:
                if e.get("写时冻票") != "":
                    self.破点.append(f"成功写树 {e.get('结点号')} 竟带冻票 {e.get('写时冻票')}")
            冻窗树痕 = c.execute(
                "SELECT COUNT(*) FROM 枚举树 WHERE 写入冻票<>''"
            ).fetchone()[0]
            if 冻窗树痕 != 0:
                self.破点.append(f"枚举树存在 {冻窗树痕} 个带冻票写入节点")
            池树 = c.execute(
                "SELECT COUNT(*) FROM 枚举树 WHERE 口号 LIKE '撞口%'"
            ).fetchone()[0]
            if 池树 != self.锤次:
                self.破点.append(f"空端口池树数 {池树} != 锤次 {self.锤次}（应有 {self.锤次} 笔真绿）")

            # 4) 收尾冻灯全灭。
            for 口 in ("口甲", "口乙", "口丙"):
                row = c.execute("SELECT 冻结 FROM 宿主口册 WHERE 口号=?", (口,)).fetchone()
                if row is None or row["冻结"] != "否":
                    self.破点.append(f"对撞结束 {口} 冻位未复位: {row['冻结'] if row else '缺口'}")
                活 = 冻.当前冻票(c, 口)
                if 活 is not None:
                    self.破点.append(f"对撞结束 {口} 仍有活票 {活['冻票号']}")

            # 5) 握手轮保证对撞真实发生。
            握手红 = [e for e in 红事件 if "轮" in e and e.get("轮", 999) < self.轮数]
            if len(握手红) < self.轮数:
                self.破点.append(f"握手冻拒 {len(握手红)} < 轮数 {self.轮数}，对撞未充分发生")

            计数 = {
                "上线线程": sorted({e["线程"] for e in self.事件 if e.get("角色")}),
                "冻拒行": len(冻拒行),
                "红事件": len(红事件),
                "握手红": len(握手红),
                "绿事件": len(绿事件),
                "池树": 池树,
                "冻票册": len(票册),
                "他拒事件": len([e for e in self.事件 if e.get("类") == "他拒"]),
                "破点": self.破点,
            }
            return {"通过": not self.破点, **计数}
        finally:
            c.close()

    def 跑(self) -> dict:
        # 清台并播种：三口各一棵根树；建永不冻结的空端口池。
        c = 连接()
        try:
            插脊枚举.演示清台(c)
            for 口, 产品 in (("口甲", "口甲树根"), ("口乙", "口乙树根"), ("口丙", "口丙树根")):
                插脊枚举.插(c, 口, 厂商="SeedVid", 产品=产品, 类码="08")
            ts = 插脊枚举.现在()
            for j in range(self.锤次):
                口 = f"撞口{j:03d}"
                c.execute(
                    "INSERT INTO 宿主口册(口号,名,态,冻结,更新时) VALUES(?,?,?,?,?)",
                    (口, f"对撞池口{j}", "空", "否", ts),
                )
            c.commit()
        finally:
            c.close()

        t1 = threading.Thread(target=self.冻拨手, name="冻拨手")
        t2 = threading.Thread(target=self.写树手, name="写树手")
        t0 = time.time()
        t1.start()
        t2.start()
        t1.join(timeout=120)
        t2.join(timeout=120)
        耗时 = round(time.time() - t0, 2)
        if t1.is_alive() or t2.is_alive():
            self.破点.append("工作线程超时未结束")
            return {"通过": False, "破点": self.破点, "耗时秒": 耗时}
        report = self.审计()
        report["耗时秒"] = 耗时
        report["事件总数"] = len(self.事件)
        return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="枚举冻结写 真双线程冻写对撞")
    parser.add_argument("--轮数", type=int, default=None)
    parser.add_argument("--锤次", type=int, default=None)
    parser.add_argument("--数据目录", type=str, default="")
    args = parser.parse_args(argv)

    if args.数据目录:
        os.environ["数据目录"] = args.数据目录
        # app.db.库路径 在导入时已定；脚本顶层已导入，直接改模块全局。
        from app import db as _db

        _db.数据目录 = Path(args.数据目录)
        _db.库路径 = Path(args.数据目录) / "插脊.db"

    料 = 读料().get("对撞", {})
    轮数 = args.轮数 or int(料.get("握手轮数", 20))
    锤次 = args.锤次 or int(料.get("锤次", 40))

    seed.初始化库()  # 建表/迁移（数据目录已在进程启动时确定或由 --数据目录 改全局）
    场 = 对撞场(轮数=轮数, 锤次=锤次)
    report = 场.跑()
    print("冻写对撞报告 " + json.dumps(report, ensure_ascii=False, indent=2))
    if report.get("通过"):
        print(
            f"对撞通过：真双线程 {report['上线线程']}，握手冻拒 {report['握手红']} 笔，"
            f"冻拒行 {report['冻拒行']} 行全部带票可滤，池绿 {report['池树']} 笔，"
            f"耗时 {report['耗时秒']}s"
        )
        return 0
    print("对撞破：" + "；".join(report.get("破点", ["未知"])))
    return 1


if __name__ == "__main__":
    sys.exit(main())
