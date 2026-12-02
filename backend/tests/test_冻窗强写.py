"""冻窗强写测试：开冻后窗内所有改树强写必须笔笔红，并落按冻票可过滤的冻拒证。

料：fixtures/冻窗强写料.json
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import app.db as dbmod  # noqa: F401  (确保 app.db 已导入，conftest patch 其全局)
from app.db import 连接
from app import seed
from app.modules import 插脊枚举
from app.modules import 枚举冻结写 as 冻

根目录 = Path(__file__).resolve().parents[2]
料路径 = 根目录 / "fixtures" / "冻窗强写料.json"
料 = json.loads(料路径.read_text(encoding="utf-8"))
红码 = 料["期望"]["红错码"]


@pytest.fixture
def 冻库():
    seed.初始化库()
    c = 连接()
    try:
        yield c
    finally:
        c.close()


def _树根结点(c, 口号: str = "口甲") -> str:
    row = c.execute(
        "SELECT 结点号 FROM 枚举树 WHERE 口号=? AND 父结点='' "
        "ORDER BY 入树时 DESC, 结点号 DESC LIMIT 1",
        (口号,),
    ).fetchone()
    assert row is not None, f"{口号} 缺树根（seed 应保证口甲有树）"
    return row["结点号"]


def _执行强写(c, 笔: dict, 树根: str):
    if 笔["入口"] == "插":
        return 插脊枚举.插(
            c,
            笔["口号"],
            厂商=笔.get("厂商", "Acme"),
            产品=笔["产品"],
            类码=笔.get("类码", "00"),
        )
    if 笔["入口"] == "钉占位":
        结点 = 树根 if 笔.get("结点") == "树根" else 笔["结点"]
        return 插脊枚举.钉占位(c, 结点, 笔.get("接口序", 0))
    raise AssertionError(f"未知强写入口: {笔['入口']}")


def test_交付物与夹具齐备():
    assert 料路径.exists()
    assert (根目录 / "fixtures" / "解冻后写树料.json").exists()
    assert (根目录 / "冻写对撞.py").exists()
    assert 料["口"] == "口甲"
    assert len(料["强写"]) >= 3
    assert 冻.冻错码.冻窗拒写.value == 红码


def test_seed口甲自带树可开冻(冻库):
    c = 冻库
    根 = c.execute(
        "SELECT COUNT(*) FROM 枚举树 WHERE 口号='口甲' AND 父结点=''",
    ).fetchone()[0]
    assert 根 >= 1, "seed 必须让可开冻的口甲有树"
    r = 冻.开冻(c, "口甲")
    assert r["冻灯"] == "亮" and r["冻票号"].startswith("冻票-")
    证 = 冻.核证(c, "口甲")
    assert 证["冻灯"] == "亮"
    assert 证["树根数"] >= 1
    assert 证["全过"] is True


def test_冻窗强写料驱动笔笔红且冻拒行按票成证(冻库):
    c = 冻库
    树根 = _树根结点(c)
    树前 = c.execute("SELECT COUNT(*) FROM 枚举树").fetchone()[0]
    钉前 = c.execute("SELECT COUNT(*) FROM 接口占位 WHERE 态='钉'").fetchone()[0]

    开 = 冻.开冻(c, 料["口"])
    票 = 开["冻票号"]
    assert 票 and 开["冻灯"] == "亮"

    红笔 = 0
    for 笔 in 料["强写"]:
        with pytest.raises(冻.冻写异常) as ei:
            _执行强写(c, 笔, 树根)
        assert ei.value.错码 == 红码, (笔["序"], ei.value.错码)
        assert ei.value.冻票号 == 票
        红笔 += 1

    assert 红笔 == len(料["强写"])

    # 证据通道（唯一）：插拔流水里每笔一行冻拒，张张带本票、错码为枚举值。
    # 按 rowid 取插入序（流水号是随机 uuid，不保证与调用同序）。
    拒行 = c.execute(
        "SELECT * FROM 插拔流水 WHERE 结果='冻拒' AND 冻票号=? ORDER BY rowid",
        (票,),
    ).fetchall()
    assert len(拒行) == len(料["强写"])
    # 按料中每笔入口推导出的流水向：插→"插"，钉占位→"钉"。
    动作列 = ["插" if 笔["入口"] == "插" else "钉" for 笔 in 料["强写"]]
    assert [r["向"] for r in 拒行] == 动作列
    assert all(r["错码"] == 红码 for r in 拒行)
    assert all(r["口号"] == "口甲" for r in 拒行)

    # 按冻票过滤的两种读法一致。
    assert len(冻.冻拒行查询(c, 冻票号=票)) == len(料["强写"])
    assert len(冻.冻拒行查询(c, 口号="口甲")) >= len(料["强写"])

    # 冻窗内不得出现有效改树：树与钉都没有新增。
    assert c.execute("SELECT COUNT(*) FROM 枚举树").fetchone()[0] == 树前
    assert c.execute("SELECT COUNT(*) FROM 接口占位 WHERE 态='钉'").fetchone()[0] == 钉前
    assert c.execute(
        "SELECT COUNT(*) FROM 枚举树 WHERE 写入冻票<>''"
    ).fetchone()[0] == 0

    # GET 核证口径。
    证 = 冻.核证(c, "口甲")
    assert 证["冻灯"] == "亮"
    assert 证["冻票号"] == 票
    assert 证["拒写有无"] is True
    assert 证["拒写行数"] == len(料["强写"])
    assert len(证["冻拒行"]) == len(料["强写"])
    assert all(p["过"] for p in 证["核对点"]), 证["核对点"]
    assert 证["全过"] is True

    # 枚口核同步吐冻态，且整口核对仍过。
    核 = 插脊枚举.枚口核(c, "口甲")
    行 = next(r for r in 核["行"] if r["口号"] == "口甲")
    assert 行["冻灯"] == "亮" and 行["冻票号"] == 票 and 行["冻核对"] == "过"
    assert 核["全过"] is True


def test_邻口冻票抬不了本口冻灯(冻库):
    c = 冻库
    乙票 = 冻.开冻(c, "口乙")["冻票号"]
    # 只冻口乙：口甲冻灯必须灭、无票。
    证甲 = 冻.核证(c, "口甲")
    assert 证甲["冻灯"] == "灭"
    assert 证甲["冻票号"] == ""
    assert 证甲["拒写有无"] is False
    证乙 = 冻.核证(c, "口乙")
    assert 证乙["冻灯"] == "亮" and 证乙["冻票号"] == 乙票
    总 = {p["口号"]: p for p in 冻.冻结总览(c)["口"]}
    assert 总["口甲"]["冻灯"] == "灭"
    assert 总["口乙"]["冻灯"] == "亮" and 总["口乙"]["冻票号"] == 乙票
    # 拿口乙的票去解口甲：串口拒绝，口甲依旧无冻灯（本来就没冻）。
    with pytest.raises(冻.冻写异常, match="属于口乙"):
        冻.解冻(c, "口甲", 乙票)
    assert 冻.核证(c, "口乙")["冻灯"] == "亮"


def test_半截开冻失败闭不留假绿(冻库):
    """半截态（冻位与冻票不一致）下写树仍必须闸死，绝不留下假写绿。"""
    c = 冻库
    树前 = c.execute("SELECT COUNT(*) FROM 枚举树").fetchone()[0]

    # 半截态 A：冻位拨到「是」但没有活票（开冻事务被截断的形态）。
    c.execute("UPDATE 宿主口册 SET 冻结='是' WHERE 口号='口甲'")
    c.commit()
    with pytest.raises(冻.冻写异常) as ei:
        插脊枚举.插(c, "口甲", 产品="半截态A强写")
    assert ei.value.错码 == 红码
    assert c.execute("SELECT COUNT(*) FROM 枚举树").fetchone()[0] == 树前
    assert c.execute(
        "SELECT COUNT(*) FROM 插拔流水 WHERE 结果='冻拒' AND 口号='口甲'"
    ).fetchone()[0] == 1
    # 核证如实报同态破点（不替半截态圆谎）。
    assert 冻.核证(c, "口甲")["全过"] is False

    # 半截态 B：正规开冻出真票后，冻位被外部拨回「否」（有票无位）。
    票 = 冻.开冻(c, "口甲")["冻票号"]
    c.execute("UPDATE 宿主口册 SET 冻结='否' WHERE 口号='口甲'")
    c.commit()
    with pytest.raises(冻.冻写异常) as ei2:
        插脊枚举.插(c, "口甲", 产品="半截态B强写")
    assert ei2.value.错码 == 红码 and ei2.value.冻票号 == 票
    assert c.execute("SELECT COUNT(*) FROM 枚举树").fetchone()[0] == 树前
    assert c.execute(
        "SELECT COUNT(*) FROM 枚举树 WHERE 写入冻票<>''"
    ).fetchone()[0] == 0


def test_冻结核证GET与流水过滤HTTP(冻库):
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    r = client.get("/api/冻结核证", params={"口号": "口甲"})
    assert r.status_code == 200
    d = r.json()
    for k in ["口号", "冻灯", "树根列", "拒写有无", "核对点", "全过"]:
        assert k in d
    assert d["树根数"] >= 1 and d["全过"] is True

    r = client.post("/api/冻结开冻", json={"口号": "口甲"})
    assert r.status_code == 200
    票 = r.json()["冻票号"]

    r = client.post("/api/插", json={"口号": "口甲", "产品": "HTTP冻窗强写"})
    assert r.status_code == 400
    detail = r.json()["detail"]
    assert detail["错码"] == 红码
    assert detail["冻票号"] == 票

    r = client.get("/api/插拔流水", params={"冻票号": 票, "结果": "冻拒"})
    assert r.status_code == 200
    行 = r.json()
    assert len(行) >= 1
    assert all(x["结果"] == "冻拒" and x["冻票号"] == 票 and x["错码"] == 红码 for x in 行)

    r = client.get("/api/冻拒行", params={"冻票号": 票})
    assert r.status_code == 200 and len(r.json()) == len(行)

    # 仅按票过滤（不带结果）应能看到整张冻窗的轨迹：开冻拨行 + 冻拒行。
    r = client.get("/api/插拔流水", params={"冻票号": 票})
    票轨迹 = r.json()
    assert any(x["结果"] == "开" and x["向"] == "冻拨" for x in 票轨迹)
    assert sum(1 for x in 票轨迹 if x["结果"] == "冻拒") == len(行)

    r = client.get("/api/冻态总览")
    assert r.status_code == 200 and r.json()["冻口数"] == 1

    r = client.get("/api/冻错码")
    码名 = {x["名"]: x["码"] for x in r.json()["错码"]}
    assert 码名["冻窗拒写"] == 红码

    r = client.get("/api/枚口核", params={"口号": "口甲"})
    口行 = r.json()["行"][0]
    assert 口行["冻灯"] == "亮" and 口行["冻票号"] == 票


def test_冻写对撞脚本真双线程(tmp_path):
    脚本 = 根目录 / "冻写对撞.py"
    assert 脚本.exists()
    env = dict(os.environ)
    env["数据目录"] = str(tmp_path / "对撞库")
    proc = subprocess.run(
        [sys.executable, str(脚本), "--轮数", "8", "--锤次", "12"],
        capture_output=True,
        text=True,
        env=env,
        timeout=180,
    )
    assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    assert "对撞通过" in proc.stdout
    assert "真双线程" in proc.stdout
    assert "写树手" in proc.stdout and "冻拨手" in proc.stdout
