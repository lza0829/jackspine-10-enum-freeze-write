from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.db import 连接
from app.modules import 插脊枚举
from app.modules import 枚举冻结写 as 冻结写

api = APIRouter()


class 插入(BaseModel):
    口号: str
    厂商: str = "Acme"
    产品: str = "外设"
    类码: str = "00"
    配置: str = "cfg0"
    幂等键: str = ""


class 钉入(BaseModel):
    结点号: str
    接口序: int = 0
    幂等键: str = ""


class 口号入(BaseModel):
    口号: str = "口甲"


class 解冻入(BaseModel):
    口号: str = "口甲"
    冻票号: str


def _脊异常响应(e: 插脊枚举.脊异常) -> HTTPException:
    错码 = getattr(e, "错码", "")
    if 错码:
        return HTTPException(
            400,
            {
                "错码": 错码,
                "消息": str(e),
                "冻票号": getattr(e, "冻票号", ""),
            },
        )
    return HTTPException(400, str(e))


def _rows(sql: str, args=()):
    c = 连接()
    try:
        return [dict(r) for r in c.execute(sql, args).fetchall()]
    finally:
        c.close()


@api.get("/api/健康")
def 健康():
    return {"ok": True, "名": "插脊"}


@api.get("/api/总览")
def 总览():
    c = 连接()
    try:
        return 插脊枚举.总览(c)
    finally:
        c.close()


@api.post("/api/演示清台")
def 演示清台():
    c = 连接()
    try:
        return 插脊枚举.演示清台(c)
    finally:
        c.close()


@api.post("/api/演示插棒")
def 演示插棒(body: 口号入 = 口号入()):
    c = 连接()
    try:
        return 插脊枚举.演示插棒(c, body.口号)
    except 插脊枚举.脊异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


@api.get("/api/宿主口")
def 宿主口():
    return _rows("SELECT * FROM 宿主口册 ORDER BY 口号")


@api.get("/api/插拔流水")
def 插拔流水(冻票号: str = "", 结果: str = ""):
    sql = "SELECT * FROM 插拔流水 WHERE 1=1"
    args: list = []
    if 冻票号:
        sql += " AND 冻票号=?"
        args.append(冻票号)
    if 结果:
        sql += " AND 结果=?"
        args.append(结果)
    sql += " ORDER BY 记时 DESC, 流水号 DESC"
    return _rows(sql, tuple(args))


@api.get("/api/冻拒行")
def 冻拒行(冻票号: str = "", 口号: str = ""):
    c = 连接()
    try:
        return 冻结写.冻拒行查询(c, 冻票号=冻票号, 口号=口号)
    finally:
        c.close()


@api.get("/api/冻态总览")
def 冻态总览():
    c = 连接()
    try:
        return 冻结写.冻结总览(c)
    finally:
        c.close()


@api.get("/api/冻结核证")
def 冻结核证(口号: str = "口甲", 冻票号: str = ""):
    c = 连接()
    try:
        return 冻结写.核证(c, 口号, 冻票号)
    except 插脊枚举.脊异常 as e:
        raise _脊异常响应(e) from e
    finally:
        c.close()


@api.get("/api/冻错码")
def 冻错码():
    return {"错码": 冻结写.冻错码表()}


@api.get("/api/枚举树")
def 枚举树():
    return _rows("SELECT * FROM 枚举树 ORDER BY 口号, 层深, 结点号")


@api.get("/api/描述符本")
def 描述符本():
    return _rows("SELECT * FROM 描述符本 ORDER BY 结点号")


@api.get("/api/接口占位")
def 接口占位():
    return _rows("SELECT * FROM 接口占位 ORDER BY 钉时 DESC")


@api.get("/api/热拔账")
def 热拔账():
    return _rows("SELECT * FROM 热拔账 ORDER BY 记时 DESC")


@api.get("/api/空桩")
def 空桩():
    return _rows("SELECT * FROM 空桩 ORDER BY 名")


@api.post("/api/插")
def 插(body: 插入):
    c = 连接()
    try:
        return 插脊枚举.插(
            c,
            body.口号,
            厂商=body.厂商,
            产品=body.产品,
            类码=body.类码,
            配置=body.配置,
            幂等键=body.幂等键,
        )
    except 插脊枚举.脊异常 as e:
        raise _脊异常响应(e) from e
    finally:
        c.close()


@api.post("/api/钉占位")
def 钉占位(body: 钉入):
    c = 连接()
    try:
        return 插脊枚举.钉占位(c, body.结点号, body.接口序, body.幂等键)
    except 插脊枚举.脊异常 as e:
        raise _脊异常响应(e) from e
    finally:
        c.close()


@api.post("/api/释占位/{占位号}")
def 释占位(占位号: str):
    c = 连接()
    try:
        return 插脊枚举.释占位(c, 占位号)
    except 插脊枚举.脊异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


@api.post("/api/拔")
def 拔(body: 口号入):
    c = 连接()
    try:
        return 插脊枚举.拔(c, body.口号)
    except 插脊枚举.脊异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


@api.get("/api/枚口核")
def 枚口核(口号: str | None = None):
    c = 连接()
    try:
        return 插脊枚举.枚口核(c, 口号)
    finally:
        c.close()


@api.post("/api/冻结开冻")
def 冻结开冻(body: 口号入 = 口号入()):
    c = 连接()
    try:
        return 冻结写.开冻(c, body.口号)
    except 插脊枚举.脊异常 as e:
        raise _脊异常响应(e) from e
    finally:
        c.close()


@api.post("/api/冻结解冻")
def 冻结解冻(body: 解冻入):
    c = 连接()
    try:
        return 冻结写.解冻(c, body.口号, body.冻票号)
    except 插脊枚举.脊异常 as e:
        raise _脊异常响应(e) from e
    finally:
        c.close()
