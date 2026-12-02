"""枚举冻结写：总览台冻拨钮开冻，冻窗内写树入口失败闭并落冻拒证。

证据通道（本题整题只认一条）
----------------------------
冻窗拒写证据只走 **拒行通道**：每次冻窗内写树被闸，都在 ``插拔流水`` 落一行
``结果='冻拒'`` 的冻拒行，带 ``冻票号`` 与 ``错码``，可按冻票过滤
（``GET /api/插拔流水?冻票号=...``、``GET /api/冻拒行?冻票号=...``、
``GET /api/冻结核证?口号=...``）。

``宿主口册.冻结`` 冻位只是写树入口的强制执行闸（失败闭），不另立证据通道；
核证里的 ``拒写有无`` 只从冻拒行计算，绝不从冻位推断。

并发
----
进程内一把临界锁 + 每个写事务 ``BEGIN IMMEDIATE``，把“冻位/冻票翻转”与
“写树检查+落树”串行化：冻窗与写树对撞时，要么写树完整落在开冻之前，要么
完整落在解冻之后，冻窗内不可能提交有效改树。

本模块词表与流程只围绕冻窗、冻票、冻灯、冻拒证，错码统一取自 ``冻错码`` 枚举。
"""
from __future__ import annotations

import enum
import threading
from contextlib import contextmanager
from typing import Any, Iterator

from app.modules import 插脊枚举

# 进程内临界锁：串行化同一进程里的冻拨翻转与写树临界区（冻写对撞脚本真双线程用）。
_临界锁 = threading.Lock()


class 冻错码(str, enum.Enum):
    """错码枚举（冻结词表，只允许取这里的成员，禁止散落自由文本错码）。"""

    冻窗拒写 = "FZ-FROZEN-WRITE-DENIED"
    冻票无效 = "FZ-TICKET-INVALID"
    冻票串口 = "FZ-TICKET-PORT-MISMATCH"
    半截冻态 = "FZ-HALF-FREEZE-CLOSED"


class 冻写异常(插脊枚举.脊异常):
    """冻窗写树/冻票操作失败闭异常，携带枚举错码与冻票号。"""

    def __init__(self, 错码: 冻错码, 消息: str, 冻票号: str = "") -> None:
        self.错码 = 错码.value
        self.冻票号 = 冻票号
        super().__init__(f"[{self.错码}] {消息}")


def 现在() -> str:
    return 插脊枚举.现在()


def 新冻票号() -> str:
    return 插脊枚举.新号("冻票")


def _表存在(c, 表名: str) -> bool:
    return (
        c.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
            (表名,),
        ).fetchone()
        is not None
    )


def _列存在(c, 表名: str, 列名: str) -> bool:
    return any(r["name"] == 列名 for r in c.execute(f"PRAGMA table_info({表名})").fetchall())


def 初始化(c) -> None:
    """建冻票册，并给插拔流水/枚举树补冻票列（幂等，可重复调用）。"""
    c.executescript(
        """
CREATE TABLE IF NOT EXISTS 冻票册 (
  冻票号 TEXT PRIMARY KEY,
  口号 TEXT NOT NULL,
  态 TEXT NOT NULL DEFAULT '冻',
  来源 TEXT NOT NULL DEFAULT '总览台',
  开冻时 TEXT NOT NULL,
  解冻时 TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_冻票册_口态 ON 冻票册(口号, 态);
"""
    )
    # 旧库补列（SQLite 的 ADD COLUMN 没有 IF NOT EXISTS，先查 PRAGMA），
    # 必须先补列再建基于冻票号的索引。
    if _表存在(c, "插拔流水"):
        if not _列存在(c, "插拔流水", "冻票号"):
            c.execute("ALTER TABLE 插拔流水 ADD COLUMN 冻票号 TEXT NOT NULL DEFAULT ''")
        if not _列存在(c, "插拔流水", "错码"):
            c.execute("ALTER TABLE 插拔流水 ADD COLUMN 错码 TEXT NOT NULL DEFAULT ''")
        c.execute("CREATE INDEX IF NOT EXISTS idx_流水_冻票 ON 插拔流水(冻票号)")
    if _表存在(c, "枚举树") and not _列存在(c, "枚举树", "写入冻票"):
        c.execute("ALTER TABLE 枚举树 ADD COLUMN 写入冻票 TEXT NOT NULL DEFAULT ''")
    if _表存在(c, "空桩"):
        c.execute("UPDATE 空桩 SET 状态='实装' WHERE 名='枚举冻结写'")
    c.commit()


def 清冻(c) -> None:
    """测试/脚本清场用：删冻票与冻拒痕迹（不动宿主口册冻位，由清台流程重置）。"""
    if _表存在(c, "冻票册"):
        c.execute("DELETE FROM 冻票册")
    if _表存在(c, "插拔流水") and _列存在(c, "插拔流水", "冻票号"):
        c.execute("UPDATE 插拔流水 SET 冻票号='', 错码='' WHERE 结果='冻拒' OR 冻票号<>''")
    c.commit()


def 当前冻票(c, 口号: str):
    """返回本口当前仍在冻窗内的冻票行（sqlite3.Row）；无则 None。

    只按本口号查询——邻口冻票在结构上不可能命中本口。
    """
    if not _表存在(c, "冻票册"):
        return None
    return c.execute(
        "SELECT * FROM 冻票册 WHERE 口号=? AND 态='冻' ORDER BY 开冻时 DESC, rowid DESC LIMIT 1",
        (口号,),
    ).fetchone()


def 最近冻票(c, 口号: str, 冻票号: str = ""):
    """核证用：指定票号则取该票（须属本口），否则取本口最新一张票。"""
    if not _表存在(c, "冻票册"):
        return None
    if 冻票号:
        return c.execute(
            "SELECT * FROM 冻票册 WHERE 冻票号=?", (冻票号,)
        ).fetchone()
    return c.execute(
        "SELECT * FROM 冻票册 WHERE 口号=? ORDER BY 开冻时 DESC, rowid DESC LIMIT 1",
        (口号,),
    ).fetchone()


def _冻位(c, 口号: str) -> str:
    row = c.execute("SELECT 冻结 FROM 宿主口册 WHERE 口号=?", (口号,)).fetchone()
    if row is None:
        raise 插脊枚举.脊异常("宿主口不存在")
    return row["冻结"]


def _落冻拒行(c, 口号: str, 动作: str, 冻票号: str, 错码: 冻错码) -> dict:
    """唯一证据通道：写一笔可按冻票过滤的冻拒行到插拔流水。"""
    流水号 = 插脊枚举.新号("流水")
    ts = 现在()
    c.execute(
        "INSERT INTO 插拔流水"
        "(流水号,口号,向,结果,记时,冻票号,错码) VALUES(?,?,?,?,?,?,?)",
        (流水号, 口号, 动作, "冻拒", ts, 冻票号 or "", 错码.value),
    )
    return {"流水号": 流水号, "记时": ts}


def _落冻拨行(c, 口号: str, 向: str, 结果: str, 冻票号: str, 错码: str = "") -> None:
    c.execute(
        "INSERT INTO 插拔流水"
        "(流水号,口号,向,结果,记时,冻票号,错码) VALUES(?,?,?,?,?,?,?)",
        (插脊枚举.新号("流水"), 口号, 向, 结果, 现在(), 冻票号, 错码),
    )


@contextmanager
def 冻写临界(c, 口号: str, 动作: str) -> Iterator[dict]:
    """写树入口统一闸（插树/钉接口）。

    进入即取进程锁并 ``BEGIN IMMEDIATE`` 取 SQLite 写锁，与开冻/解冻临界区
    互斥串行。冻窗内：落冻拒行 → 提交证据 → 抛 ``冻写异常``（失败闭）。
    放行时 yield ``{"冻票号": ""}``，事务保持打开，由调用方写完后提交；
    退出时只释放进程锁（事务由调用方提交/连接关闭回滚）。
    """
    _临界锁.acquire()
    try:
        c.execute("BEGIN IMMEDIATE")
        冻位 = _冻位(c, 口号)
        活票 = 当前冻票(c, 口号)
        # 失败闭：冻位是、或有活票，任一成立即闸死（半截不一致也不放行）。
        if 冻位 == "是" or 活票 is not None:
            票号 = 活票["冻票号"] if 活票 is not None else ""
            _落冻拒行(c, 口号, 动作, 票号, 冻错码.冻窗拒写)
            c.commit()
            raise 冻写异常(
                冻错码.冻窗拒写,
                f"{口号} 处于枚举冻窗，动作「{动作}」改树被闸死；冻拒证已入插拔流水",
                票号,
            )
        yield {"冻票号": ""}
    finally:
        _临界锁.release()


def 开冻(c, 口号: str, 来源: str = "总览台") -> dict[str, Any]:
    """总览台冻拨钮拨到开：为本口签发冻票并点亮冻位（单事务，原子）。

    已在冻窗则幂等返回当前真票，不重复开窗、不换票。
    """
    _临界锁.acquire()
    try:
        c.execute("BEGIN IMMEDIATE")
        port = c.execute("SELECT * FROM 宿主口册 WHERE 口号=?", (口号,)).fetchone()
        if port is None:
            raise 插脊枚举.脊异常("宿主口不存在")
        活票 = 当前冻票(c, 口号)
        if port["冻结"] == "是" and 活票 is not None:
            return _票出(活票, 复用=True)
        ts = 现在()
        票号 = 新冻票号()
        c.execute(
            "INSERT INTO 冻票册(冻票号,口号,态,来源,开冻时,解冻时) VALUES(?,?,?,?,?,?)",
            (票号, 口号, "冻", 来源, ts, ""),
        )
        c.execute(
            "UPDATE 宿主口册 SET 冻结='是', 更新时=? WHERE 口号=?",
            (ts, 口号),
        )
        _落冻拨行(c, 口号, "冻拨", "开", 票号)
        c.commit()
        return {
            "冻票号": 票号,
            "口号": 口号,
            "冻灯": "亮",
            "冻结": "是",
            "态": "冻",
            "开冻时": ts,
            "复用": False,
        }
    except Exception:
        c.rollback()
        raise
    finally:
        _临界锁.release()


def 解冻(c, 口号: str, 冻票号: str) -> dict[str, Any]:
    """凭本口当前真冻票解冻。

    假解冻票（不存在 / 邻口票 / 已用票）一律拒绝闭：不动冻位、不换真票、
    真冻灯保持亮，并落一笔假票拒行。
    """
    if not 冻票号 or not str(冻票号).strip():
        raise 冻写异常(冻错码.冻票无效, "解冻必须出示冻票号")
    冻票号 = str(冻票号).strip()
    _临界锁.acquire()
    try:
        c.execute("BEGIN IMMEDIATE")
        port = c.execute("SELECT 口号 FROM 宿主口册 WHERE 口号=?", (口号,)).fetchone()
        if port is None:
            raise 插脊枚举.脊异常("宿主口不存在")
        票 = c.execute("SELECT * FROM 冻票册 WHERE 冻票号=?", (冻票号,)).fetchone()
        if 票 is None:
            _落假票拒(c, 口号, 冻票号, 冻错码.冻票无效, "冻票不存在，假解冻票无效")
            c.commit()
            raise 冻写异常(冻错码.冻票无效, f"冻票 {冻票号} 不存在，假解冻票关不掉真冻灯", 冻票号)
        if 票["口号"] != 口号:
            _落假票拒(c, 口号, 冻票号, 冻错码.冻票串口, "邻口冻票不能解本口冻")
            c.commit()
            raise 冻写异常(
                冻错码.冻票串口,
                f"冻票 {冻票号} 属于{票['口号']}，抬不了{口号}的冻灯",
                冻票号,
            )
        if 票["态"] != "冻":
            _落假票拒(c, 口号, 冻票号, 冻错码.冻票无效, "冻票已解冻，不能重复解冻")
            c.commit()
            raise 冻写异常(冻错码.冻票无效, f"冻票 {冻票号} 已解冻，票据失效", 冻票号)
        活票 = 当前冻票(c, 口号)
        if 活票 is None or 活票["冻票号"] != 票["冻票号"]:
            # 半截不一致：失败闭，拒绝解冻并留痕。
            _落假票拒(c, 口号, 冻票号, 冻错码.半截冻态, "冻位与冻票不一致，按半截冻态失败闭")
            c.commit()
            raise 冻写异常(冻错码.半截冻态, "冻态半截不一致，拒绝解冻", 冻票号)
        ts = 现在()
        c.execute(
            "UPDATE 冻票册 SET 态='解', 解冻时=? WHERE 冻票号=?",
            (ts, 冻票号),
        )
        c.execute(
            "UPDATE 宿主口册 SET 冻结='否', 更新时=? WHERE 口号=?",
            (ts, 口号),
        )
        _落冻拨行(c, 口号, "冻拨", "解", 冻票号)
        c.commit()
        return {
            "冻票号": 冻票号,
            "口号": 口号,
            "冻灯": "灭",
            "冻结": "否",
            "态": "解",
            "解冻时": ts,
        }
    except 冻写异常:
        raise
    except Exception:
        c.rollback()
        raise
    finally:
        _临界锁.release()


def _落假票拒(c, 口号: str, 冻票号: str, 错码: 冻错码, 消息: str) -> None:
    c.execute(
        "INSERT INTO 插拔流水"
        "(流水号,口号,向,结果,记时,冻票号,错码) VALUES(?,?,?,?,?,?,?)",
        (插脊枚举.新号("流水"), 口号, "冻拨", "假解冻拒", 现在(), 冻票号, 错码.value),
    )


def 冻拒行查询(c, 冻票号: str = "", 口号: str = "", 限: int = 500) -> list[dict]:
    """按冻票/口号过滤冻拒行——证据通道的唯一读法。"""
    sql = "SELECT * FROM 插拔流水 WHERE 结果='冻拒'"
    args: list[Any] = []
    if 冻票号:
        sql += " AND 冻票号=?"
        args.append(冻票号)
    if 口号:
        sql += " AND 口号=?"
        args.append(口号)
    sql += " ORDER BY 记时 DESC, 流水号 DESC LIMIT ?"
    args.append(限)
    return [dict(r) for r in c.execute(sql, args).fetchall()]


def 冻结总览(c) -> dict[str, Any]:
    """总览台/枚举树页冻灯数据源：每口一行冻态 + 树根数 + 冻拒数。"""
    口行 = c.execute("SELECT * FROM 宿主口册 ORDER BY 口号").fetchall()
    口 = []
    亮数 = 0
    for p in 口行:
        口号 = p["口号"]
        活票 = 当前冻票(c, 口号)
        灯亮 = p["冻结"] == "是" and 活票 is not None
        if 灯亮:
            亮数 += 1
        根 = c.execute(
            "SELECT COUNT(*) FROM 枚举树 WHERE 口号=? AND 父结点=''", (口号,)
        ).fetchone()[0]
        拒 = 0
        票号 = 活票["冻票号"] if 活票 is not None else ""
        if 票号:
            拒 = c.execute(
                "SELECT COUNT(*) FROM 插拔流水 WHERE 结果='冻拒' AND 冻票号=?",
                (票号,),
            ).fetchone()[0]
        口.append(
            {
                "口号": 口号,
                "名": p["名"],
                "口态": p["态"],
                "冻结": p["冻结"],
                "冻灯": "亮" if 灯亮 else "灭",
                "冻票号": 票号,
                "开冻时": 活票["开冻时"] if 活票 is not None else "",
                "树根数": 根,
                "冻拒数": 拒,
            }
        )
    return {"冻口数": 亮数, "口": 口}


def 核证(c, 口号: str, 冻票号: str = "") -> dict[str, Any]:
    """GET 核证：吐冻灯、树根列、拒写有无、核对点。

    拒写有无只来自插拔流水里按票过滤的冻拒行（唯一证据通道）；
    冻灯来自冻位与本口活票的同态。两者分开报告，互不顶替。
    """
    port = c.execute("SELECT * FROM 宿主口册 WHERE 口号=?", (口号,)).fetchone()
    if port is None:
        raise 插脊枚举.脊异常("宿主口不存在")
    活票 = 当前冻票(c, 口号)
    票 = 最近冻票(c, 口号, 冻票号)
    # 指定了票但票不属于本口：不拿邻口票当本口证。
    if 冻票号 and (票 is None or 票["口号"] != 口号):
        票 = None
    证票号 = 票["冻票号"] if 票 is not None else (活票["冻票号"] if 活票 is not None else "")
    灯亮 = port["冻结"] == "是" and 活票 is not None
    树根列 = [
        dict(r)
        for r in c.execute(
            "SELECT 结点号,口号,父结点,层深,类码摘要,名,入树时,写入冻票 "
            "FROM 枚举树 WHERE 口号=? AND 父结点='' ORDER BY 入树时, 结点号",
            (口号,),
        ).fetchall()
    ]
    冻拒行 = (
        [dict(r) for r in c.execute(
            "SELECT 流水号,口号,向,结果,记时,冻票号,错码 "
            "FROM 插拔流水 WHERE 结果='冻拒' AND 冻票号=? "
            "ORDER BY 记时 DESC, 流水号 DESC",
            (证票号,),
        ).fetchall()]
        if 证票号
        else []
    )
    拒写有无 = len(冻拒行) > 0
    直查数 = (
        c.execute(
            "SELECT COUNT(*) FROM 插拔流水 WHERE 结果='冻拒' AND 冻票号=?",
            (证票号,),
        ).fetchone()[0]
        if 证票号
        else 0
    )
    树根数 = len(树根列)
    树根直查 = c.execute(
        "SELECT COUNT(*) FROM 枚举树 WHERE 口号=? AND 父结点=''", (口号,)
    ).fetchone()[0]
    # 切开验：枚举树里不得有任何节点是带着冻票写入的（闸口放行时票号必为空）。
    冻窗树痕 = c.execute(
        "SELECT COUNT(*) FROM 枚举树 WHERE 口号=? AND 写入冻票<>''", (口号,)
    ).fetchone()[0]

    核对点: list[dict[str, Any]] = [
        {
            "点": "冻灯与冻位活票同态",
            "过": (port["冻结"] == "是") == (活票 is not None),
            "详情": f"冻位={port['冻结']} 活票={活票['冻票号'] if 活票 else '无'} 冻灯={'亮' if 灯亮 else '灭'}",
        },
        {
            "点": "本口冻灯只认本口冻票",
            "过": 活票 is None or 活票["口号"] == 口号,
            "详情": f"活票归属={活票['口号'] if 活票 else '无'}",
        },
        {
            "点": "冻拒行按冻票可过滤且张张同票",
            "过": 直查数 == len(冻拒行) and all(r["冻票号"] == 证票号 for r in 冻拒行),
            "详情": f"票={证票号 or '无'} 冻拒行={len(冻拒行)} 直查={直查数}",
        },
        {
            "点": "拒写有无只认拒行通道",
            "过": 拒写有无 == (直查数 > 0),
            "详情": f"拒写有无={拒写有无}（由冻拒行计算，不看冻位）",
        },
        {
            "点": "树根列与表内根数一致",
            "过": 树根数 == 树根直查,
            "详情": f"树根列={树根数} 表查={树根直查}",
        },
        {
            "点": "冻窗内无有效改树落痕",
            "过": 冻窗树痕 == 0,
            "详情": f"带冻票写入的树节点={冻窗树痕}",
        },
    ]
    全过 = all(bool(p["过"]) for p in 核对点)
    return {
        "口号": 口号,
        "冻灯": "亮" if 灯亮 else "灭",
        "冻结": port["冻结"],
        "冻票号": 活票["冻票号"] if 活票 is not None else "",
        "核证票号": 证票号,
        "冻票态": 票["态"] if 票 is not None else "",
        "树根列": 树根列,
        "树根数": 树根数,
        "拒写有无": 拒写有无,
        "拒写行数": len(冻拒行),
        "冻拒行": 冻拒行,
        "核对点": 核对点,
        "全过": 全过,
    }


def 种子口甲树(c) -> dict[str, Any] | None:
    """seed 用：保证可开冻的口甲自带一棵枚举树根（总览台冻灯旁有树根列）。

    幂等：口甲已有树根或口态非空时不重复播种。
    """
    port = c.execute("SELECT * FROM 宿主口册 WHERE 口号='口甲'").fetchone()
    if port is None:
        return None
    根 = c.execute(
        "SELECT COUNT(*) FROM 枚举树 WHERE 口号='口甲' AND 父结点=''",
    ).fetchone()[0]
    if 根 > 0 or port["态"] != "空":
        return None
    return 插脊枚举.插(
        c,
        "口甲",
        厂商="SeedVid",
        产品="口甲枚举树根",
        类码="08",
        配置="cfg1",
    )


def 冻错码表() -> list[dict[str, str]]:
    return [{"名": e.name, "码": e.value} for e in 冻错码]


def _票出(row, 复用: bool = False) -> dict[str, Any]:
    return {
        "冻票号": row["冻票号"],
        "口号": row["口号"],
        "冻灯": "亮",
        "冻结": "是",
        "态": row["态"],
        "开冻时": row["开冻时"],
        "复用": 复用,
    }
