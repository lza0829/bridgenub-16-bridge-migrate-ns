from typing import Optional

from fastapi import APIRouter, Body, HTTPException
from pydantic import BaseModel

from app.db import 连接
from app.modules import 桥纽栈, 桥迁域闸

api = APIRouter()


def 行(r):
    return dict(r) if r is not None else None


@api.get("/健康")
def 健康():
    return {"ok": True, "服务": "桥纽"}


@api.get("/总览")
def 总览():
    c = 连接()
    try:
        return 桥纽栈.总览(c)
    finally:
        c.close()


@api.get("/空桩")
def 空桩列表():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 空桩 ORDER BY 名").fetchall()]
    c.close()
    return rows


@api.get("/网域袋")
def 列域():
    c = 连接()
    try:
        rows = [行(r) for r in c.execute("SELECT * FROM 网域袋 ORDER BY 入册时, 域号").fetchall()]
        return 桥迁域闸.网域袋视图(c, rows)
    finally:
        c.close()


@api.get("/对端口")
def 列对():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 对端口 ORDER BY 成对时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/桥盘台")
def 列桥():
    c = 连接()
    try:
        rows = [行(r) for r in c.execute("SELECT * FROM 桥盘台 ORDER BY 建时 DESC").fetchall()]
        return 桥迁域闸.桥盘台视图(c, rows)
    finally:
        c.close()


@api.get("/挂缆单")
def 列缆():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 挂缆单 ORDER BY 挂时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/通断试")
def 列试():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 通断试 ORDER BY 记时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/拆缆账")
def 列拆():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 拆缆账 ORDER BY 记时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/桥纽核")
def 核():
    c = 连接()
    try:
        return 桥纽栈.桥纽核(c)
    finally:
        c.close()


@api.post("/演示清台")
def 清台():
    c = 连接()
    try:
        return 桥纽栈.演示清台(c)
    finally:
        c.close()


@api.post("/演示成对")
def 成对():
    c = 连接()
    try:
        return 桥纽栈.演示成对(c)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 建桥体(BaseModel):
    域号: str = "域甲"


@api.post("/演示建桥")
def 建桥(body: 建桥体):
    c = 连接()
    try:
        return 桥纽栈.演示建桥(c, body.域号)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 挂缆体(BaseModel):
    桥号: str = ""
    口名: str = ""


@api.post("/挂缆入桥")
def 挂缆(body: 挂缆体):
    c = 连接()
    try:
        return 桥纽栈.挂缆入桥(c, body.桥号, body.口名)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 忙体(BaseModel):
    缆号: str = ""


@api.post("/占忙点")
def 占忙(body: 忙体):
    c = 连接()
    try:
        return 桥纽栈.占忙点(c, body.缆号)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 拆体(BaseModel):
    缆号: str


@api.post("/强拆挂缆")
def 强拆(body: 拆体):
    c = 连接()
    try:
        return 桥纽栈.强拆挂缆(c, body.缆号)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 试体(BaseModel):
    源口: str = ""
    目标口: str = ""


@api.post("/通断一试")
def 一试(body: 试体):
    c = 连接()
    try:
        return 桥纽栈.通断一试(c, body.源口, body.目标口)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


# ===========================================================================
# 桥迁域闸（题 16：bridge-migrate-ns）
# ===========================================================================
class 迁域体(BaseModel):
    桥号: str = ""
    目标域: str = ""


@api.post("/桥迁域")
@api.post("/再迁")
@api.post("/迁徙桥")
def 桥迁域端点(body: 迁域体 = Body(default_factory=迁域体)):
    """源桥连同挂缆迁域；成功交出迁链封印（源域/目标域/桥号/封印号）。

    首迁与再迁同一闸口；每次都签发新封印号。空体亦可（自动选最新桥、
    按写死样张甲->乙自动翻向）。
    """
    c = 连接()
    try:
        return 桥迁域闸.桥迁域(c, body.桥号, body.目标域)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 回写源体(BaseModel):
    桥号: str = ""
    # None = 未带凭证，按桥碰册上当前封；"" = 显式空封印栏 -> 迁链封印空。
    封印号: Optional[str] = None
    封印串: str = ""
    源口: str = ""


@api.post("/回写源")
@api.post("/回写源口")
@api.post("/源口回写")
def 回写源端点(body: 回写源体 = Body(default_factory=回写源体)):
    """对源域口回写：必须碰迁链封印；无封/空封/串桥一律红且不落假忙。"""
    c = 连接()
    try:
        return 桥迁域闸.回写源(
            c,
            桥号=body.桥号,
            封印号=body.封印号,
            封印串=body.封印串,
            源口=body.源口,
        )
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


class 抽封体(BaseModel):
    封印号: str = ""
    桥号: str = ""


@api.post("/抽迁链封印")
def 抽封端点(body: 抽封体 = Body(default_factory=抽封体)):
    c = 连接()
    try:
        return 桥迁域闸.抽封印(c, body.封印号, body.桥号)
    except 桥纽栈.桥纽异常 as e:
        raise HTTPException(400, str(e)) from e
    finally:
        c.close()


@api.post("/迁域拉起核验")
def 拉起核验端点():
    """拉起核验：半截迁徙收口，禁双忙。"""
    c = 连接()
    try:
        return 桥迁域闸.拉起核验(c)
    finally:
        c.close()


@api.get("/迁域核")
def 迁域核端点():
    c = 连接()
    try:
        return 桥迁域闸.迁域核(c)
    finally:
        c.close()


@api.get("/迁徙册")
def 迁徙册端点():
    c = 连接()
    try:
        return 桥迁域闸.列迁徙册(c)
    finally:
        c.close()


@api.get("/迁链封印")
def 封印列端点():
    """迁链封印通道即迁徙册；返回册上全部封印行。"""
    c = 连接()
    try:
        return 桥迁域闸.列迁徙册(c)
    finally:
        c.close()


@api.get("/迁写日志")
def 迁写日志端点(键: str = ""):
    c = 连接()
    try:
        return 桥迁域闸.列迁写日志(c, 键)
    finally:
        c.close()


@api.get("/源回写账")
def 源回写账端点():
    c = 连接()
    try:
        return 桥迁域闸.列源回写账(c)
    finally:
        c.close()
