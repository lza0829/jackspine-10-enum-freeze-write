"""解冻后写树测试：开冻→改树红→真票解冻→改树绿；假解冻票单独无效。

料：fixtures/解冻后写树料.json
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.db import 连接
from app import seed
from app.modules import 插脊枚举
from app.modules import 枚举冻结写 as 冻

根目录 = Path(__file__).resolve().parents[2]
料 = json.loads((根目录 / "fixtures" / "解冻后写树料.json").read_text(encoding="utf-8"))
假票号 = 料["假解冻"]["假票号"]
红码 = 料["期望"]["冻窗红错码"]


@pytest.fixture
def 冻库():
    seed.初始化库()
    c = 连接()
    try:
        yield c
    finally:
        c.close()


def test_seed口甲有树且冻态可核(冻库):
    c = 冻库
    证 = 冻.核证(c, "口甲")
    assert 证["树根数"] >= 1
    assert 证["冻灯"] == "灭"
    assert 证["全过"] is True
    # seed 的口甲树是有效树：枚口核全过。
    assert 插脊枚举.枚口核(c, "口甲")["全过"] is True


def test_假解冻无效(冻库):
    """假解冻票用例（必须单独绿）：假票/不存在票关不掉真冻灯，真票随后仍可解冻。"""
    c = 冻库
    开 = 冻.开冻(c, "口甲")
    真票 = 开["冻票号"]
    assert 冻.核证(c, "口甲")["冻灯"] == "亮"

    # 1) 料里的假解冻票：枚举错码 FZ-TICKET-INVALID。
    with pytest.raises(冻.冻写异常) as ei:
        冻.解冻(c, "口甲", 假票号)
    assert ei.value.错码 == 冻.冻错码.冻票无效.value
    assert 假票号 in str(ei.value)

    # 2) 真冻灯不灭、真票不变、冻位仍是是。
    证 = 冻.核证(c, "口甲")
    assert 证["冻灯"] == "亮"
    assert 证["冻票号"] == 真票
    assert c.execute("SELECT 冻结 FROM 宿主口册 WHERE 口号='口甲'").fetchone()["冻结"] == "是"

    # 3) 假票拒留痕（假解冻拒行），但它不是写树冻拒证。
    假行 = c.execute(
        "SELECT COUNT(*) FROM 插拔流水 WHERE 结果='假解冻拒' AND 冻票号=?",
        (假票号,),
    ).fetchone()[0]
    assert 假行 == 1
    assert 冻.冻拒行查询(c, 冻票号=假票号) == []

    # 4) 空票同样无效。
    with pytest.raises(冻.冻写异常) as ei2:
        冻.解冻(c, "口甲", "")
    assert ei2.value.错码 == 冻.冻错码.冻票无效.value
    assert 冻.核证(c, "口甲")["冻灯"] == "亮"

    # 5) 真票解冻成功，灯灭；解冻后在 seed 树根上钉接口，写树绿。
    解 = 冻.解冻(c, "口甲", 真票)
    assert 解["冻灯"] == "灭" and 解["态"] == "解"
    根 = c.execute(
        "SELECT 结点号 FROM 枚举树 WHERE 口号='口甲' AND 父结点='' LIMIT 1"
    ).fetchone()["结点号"]
    pin = 插脊枚举.钉占位(c, 根, 接口序=0)
    assert pin["态"] == "钉"


def test_解冻后写树料全流程红到绿(冻库):
    c = 冻库
    # 按料“起手=清台空口”：清成三个空口，故事从口甲空口起笔，绿写用插树。
    插脊枚举.演示清台(c)

    # 开冻。
    开 = 冻.开冻(c, "口甲")
    票 = 开["冻票号"]
    assert 开["冻灯"] == "亮"

    # 开冻后改树应红。
    with pytest.raises(冻.冻写异常) as ei:
        插脊枚举.插(c, "口甲", 产品="冻窗内改树应被拒", 类码="08")
    assert ei.value.错码 == 红码 and ei.value.冻票号 == 票
    证红 = 冻.核证(c, "口甲")
    assert 证红["冻灯"] == "亮"
    assert 证红["拒写有无"] is True and 证红["拒写行数"] == 1
    assert all(p["过"] for p in 证红["核对点"])

    # 假解冻票无效，灯不灭。
    with pytest.raises(冻.冻写异常) as ei假:
        冻.解冻(c, "口甲", 假票号)
    assert ei假.value.错码 == "FZ-TICKET-INVALID"
    assert 冻.核证(c, "口甲")["冻票号"] == 票

    # 邻口真票也解不了本口。
    乙票 = 冻.开冻(c, "口乙")["冻票号"]
    with pytest.raises(冻.冻写异常) as ei邻:
        冻.解冻(c, "口甲", 乙票)
    assert ei邻.value.错码 == "FZ-TICKET-PORT-MISMATCH"
    assert 冻.核证(c, "口甲")["冻灯"] == "亮"

    # 真票解冻。
    解 = 冻.解冻(c, "口甲", 票)
    assert 解["冻灯"] == "灭"
    assert c.execute("SELECT 冻结 FROM 宿主口册 WHERE 口号='口甲'").fetchone()["冻结"] == "否"
    assert c.execute("SELECT 态 FROM 冻票册 WHERE 冻票号=?", (票,)).fetchone()["态"] == "解"

    # 解冻后改树应绿：新树根落库，且不带冻票痕。
    绿 = 插脊枚举.插(c, "口甲", 厂商="AfterFreeze", 产品="解冻后新树", 类码="08")
    assert 绿["态"] == "有树" and 绿["写时冻票"] == ""
    树行 = c.execute("SELECT * FROM 枚举树 WHERE 结点号=?", (绿["结点号"],)).fetchone()
    assert 树行["口号"] == "口甲" and 树行["写入冻票"] == ""
    assert c.execute("SELECT 态 FROM 宿主口册 WHERE 口号='口甲'").fetchone()["态"] == "有树"

    # 历史冻拒证不随解冻消失：旧票仍可过滤到那笔红行。
    旧证 = 冻.冻拒行查询(c, 冻票号=票)
    assert len(旧证) == 1 and 旧证[0]["结果"] == "冻拒"
    证旧 = 冻.核证(c, "口甲", 票)
    assert 证旧["拒写有无"] is True and 证旧["冻灯"] == "灭"
    assert 证旧["全过"] is True

    # 枚口核全过（口甲有树无钉）。
    核 = 插脊枚举.枚口核(c, "口甲")
    assert 核["全过"] is True
    甲行 = next(r for r in 核["行"] if r["口号"] == "口甲")
    assert 甲行["冻灯"] == "灭" and 甲行["冻票号"] == ""


def test_抽掉冻证后再改树切开验(冻库):
    """抽掉冻拒证（删行）后：核证的拒写有无必须翻假（证据只认行通道），
    但冻灯/冻位仍在、闸仍闭；再强写补新证；解冻后写树绿。"""
    c = 冻库
    插脊枚举.演示清台(c)
    票 = 冻.开冻(c, "口甲")["冻票号"]

    with pytest.raises(冻.冻写异常):
        插脊枚举.插(c, "口甲", 产品="抽证前强写")
    assert 冻.核证(c, "口甲", 票)["拒写有无"] is True

    # 抽掉冻证：物理删除本票冻拒行。
    c.execute("DELETE FROM 插拔流水 WHERE 结果='冻拒' AND 冻票号=?", (票,))
    c.commit()
    证抽 = 冻.核证(c, "口甲", 票)
    assert 证抽["拒写有无"] is False
    assert 证抽["拒写行数"] == 0
    # 灯是状态不是证据：冻位+活票仍在，灯仍亮。
    assert 冻.核证(c, "口甲")["冻灯"] == "亮"

    # 切开再改：冻窗内再强写，闸照样拒绝并补出新的冻拒行。
    with pytest.raises(冻.冻写异常) as ei:
        插脊枚举.插(c, "口甲", 产品="抽证后再强写")
    assert ei.value.错码 == 红码 and ei.value.冻票号 == 票
    assert 冻.核证(c, "口甲", 票)["拒写有无"] is True

    # 真票解冻后再改树，绿。
    冻.解冻(c, "口甲", 票)
    绿 = 插脊枚举.插(c, "口甲", 产品="抽证切开后的绿写")
    assert 绿["结点号"] and 绿["写时冻票"] == ""
    assert c.execute("SELECT COUNT(*) FROM 枚举树 WHERE 口号='口甲'").fetchone()[0] == 1


def test_解冻写树HTTP全链路(冻库):
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    # 清台成空口，保证 HTTP 绿写用 /api/插 可成。
    c = 连接()
    try:
        插脊枚举.演示清台(c)
    finally:
        c.close()

    r = client.post("/api/冻结开冻", json={"口号": "口甲"})
    assert r.status_code == 200
    票 = r.json()["冻票号"]

    r = client.post("/api/插", json={"口号": "口甲", "产品": "HTTP冻窗红"})
    assert r.status_code == 400
    assert r.json()["detail"]["错码"] == 红码

    r = client.post("/api/冻结解冻", json={"口号": "口甲", "冻票号": 假票号})
    assert r.status_code == 400
    assert r.json()["detail"]["错码"] == "FZ-TICKET-INVALID"
    r = client.get("/api/冻结核证", params={"口号": "口甲"})
    assert r.json()["冻灯"] == "亮" and r.json()["冻票号"] == 票

    r = client.post("/api/冻结解冻", json={"口号": "口甲", "冻票号": 票})
    assert r.status_code == 200 and r.json()["冻灯"] == "灭"

    r = client.post("/api/插", json={"口号": "口甲", "产品": "HTTP解冻绿"})
    assert r.status_code == 200
    body = r.json()
    assert body["态"] == "有树" and body["写时冻票"] == ""

    r = client.get("/api/插拔流水", params={"冻票号": 票, "结果": "冻拒"})
    assert r.status_code == 200 and len(r.json()) == 1
