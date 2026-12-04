# -*- coding: utf-8 -*-
"""题 16 验收二：回写源碰封印。

序列（与验收口令一致）：
  先回写源碰封印 -> 红（错码 迁链封印空，日志键 src-ns-ghost，源假忙不落）；
  再迁 -> 后链在目标 -> 绿；
  持有效封印回写 -> 绿；抽走封印后再回写 -> 红；
  邻桥封印串用 -> 邻桥封印禁串；再迁必须换新封印号。
"""
from __future__ import annotations

import logging

from app.modules.桥纽栈 import 桥纽异常


def _鬼日志行数(client, 键: str = "src-ns-ghost") -> int:
    rows = client.get("/迁写日志").json()
    return sum(1 for r in rows if r["键"] == 键)


def test_先回写源碰封印红_再迁后链在目标绿(造忙链, caplog):
    client = 造忙链["client"]
    桥号 = 造忙链["桥号"]
    缆号 = 造忙链["缆号"]

    # 1) 未迁、册上无封：回写源（不带凭证键）碰封印 -> 红。
    r = client.post("/回写源", json={"桥号": 桥号})
    assert r.status_code == 200, r.text
    红 = r.json()
    assert 红["ok"] is False and 红["红"] is True
    assert 红["错码"] == "迁链封印空"
    assert 红["日志键"] == "src-ns-ghost"
    assert 红["源假忙"] is False

    # 2) 显式空封印栏（封印号=""）同样红，错码即「迁链封印空」。
    r空 = client.post("/回写源口", json={"桥号": 桥号, "封印号": ""})
    空 = r空.json()
    assert 空["ok"] is False
    assert 空["错码"] == "迁链封印空"
    assert 空["日志键"] == "src-ns-ghost"

    # 3) 日志键 src-ns-ghost 落库；且 caplog 能抓到同名日志键。
    assert _鬼日志行数(client) >= 2
    from app.db import 连接
    from app.modules import 桥迁域闸 as 闸

    c = 连接()
    try:
        with caplog.at_level(logging.WARNING, logger="bridgenub.桥迁域闸"):
            直红 = 闸.回写源(c, 桥号=桥号, 封印号="")
        assert 直红["错码"] == "迁链封印空"
        assert any("src-ns-ghost" in rec.getMessage() for rec in caplog.records)
        鬼账 = c.execute(
            "SELECT COUNT(*) FROM 源回写账 WHERE 日志键='src-ns-ghost' AND 结果='拒'"
        ).fetchone()[0]
        assert 鬼账 >= 3
        # 红路径不得改动忙态：原缆仍是源域甲的忙缆（此时尚未迁，源忙合法）。
        缆 = c.execute("SELECT * FROM 挂缆单 WHERE 缆号=?", (缆号,)).fetchone()
        assert 缆["态"] == "忙" and 缆["域号"] == "域甲"
    finally:
        c.close()

    # 4) 再迁（首迁）成功：后链在目标 -> 绿，交出封印。
    迁 = client.post("/桥迁域", json={"桥号": 桥号}).json()
    assert 迁["ok"] is True
    封印号 = 迁["封印号"]
    assert 封印号 and 迁["封印串"] == f"域甲|域乙|{桥号}"

    # 5) 持封印回写源 -> 碰封通过 -> 绿；桥链仍只在目标侧忙，不双忙。
    准 = client.post("/回写源", json={"桥号": 桥号, "封印号": 封印号}).json()
    assert 准["ok"] is True and 准["碰封印"] is True
    assert 准["封印号"] == 封印号
    assert 准["源忙"] is False and 准["目标忙"] is True
    assert 准["桥域前缀"] == "域乙"

    # 6) 抽走迁链封印后再回写源 -> 必须红（无封即错，源假忙不得复亮）。
    抽 = client.post("/抽迁链封印", json={"封印号": 封印号}).json()
    assert 抽["ok"] is True and 封印号 in 抽["抽走封印号"]
    抽后 = client.post("/回写源", json={"桥号": 桥号}).json()
    assert 抽后["ok"] is False
    assert 抽后["错码"] == "迁链封印空"
    旧封回写 = client.post("/回写源", json={"桥号": 桥号, "封印号": 封印号}).json()
    assert 旧封回写["ok"] is False
    assert 旧封回写["错码"] == "迁链封印空"
    assert _鬼日志行数(client) >= 5

    # 7) 抽封后物理态不变：缆仍挂目标域乙且忙，源侧清空，无双忙。
    核 = client.get("/桥纽核").json()
    # 册已抽空，核退化为桥当前视角；直接落库对拍硬不变量。
    c = 连接()
    try:
        assert c.execute("SELECT 所属域 FROM 桥盘台 WHERE 桥号=?", (桥号,)).fetchone()[0] == "域乙"
        缆行 = c.execute("SELECT 域号,态 FROM 挂缆单 WHERE 缆号=?", (缆号,)).fetchone()
        assert (缆行["域号"], 缆行["态"]) == ("域乙", "忙")
        assert c.execute(
            "SELECT COUNT(*) FROM 挂缆单 WHERE 桥号=? AND 域号='域甲' AND 态='忙'", (桥号,)
        ).fetchone()[0] == 0
        assert c.execute(
            "SELECT COUNT(*) FROM 挂缆单 WHERE 桥号=? AND 域号='域乙' AND 态='忙'", (桥号,)
        ).fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM 迁徙册").fetchone()[0] == 0
    finally:
        c.close()
    assert 核["核对位"] == "通过"  # 抽封是演练动作，不造成主链漂移


def test_邻桥迁链封印禁串(造忙链):
    client = 造忙链["client"]
    桥1 = 造忙链["桥号"]
    # 桥1 迁到域乙，拿到自己的封印。
    s1 = client.post("/桥迁域", json={"桥号": 桥1}).json()["封印号"]

    # 邻桥桥2 在域甲建桥、成对新对端、挂新缆并占忙（源忙样张）。
    pair2 = client.post("/演示成对").json()
    桥2 = client.post("/演示建桥", json={"域号": "域甲"}).json()["桥号"]
    缆2 = client.post(
        "/挂缆入桥", json={"桥号": 桥2, "口名": pair2["甲端"]}
    ).json()
    assert 缆2["口名"] == pair2["甲端"]
    client.post("/占忙点", json={"缆号": 缆2["缆号"]})

    # 拿桥1 的封印给桥2 回写 -> 串桥，红且错码为邻桥封印禁串。
    r = client.post("/回写源", json={"桥号": 桥2, "封印号": s1})
    assert r.status_code == 200
    串 = r.json()
    assert 串["ok"] is False
    assert 串["错码"] == "邻桥封印禁串"
    assert 串["日志键"] == "src-ns-ghost"

    # 用桥1 的三字段样张串给桥2 背书，同样禁串。
    r串 = client.post(
        "/回写源",
        json={"桥号": 桥2, "封印串": f"域甲|域乙|{桥1}"},
    )
    assert r串.json()["错码"] == "邻桥封印禁串"

    # 桥2 自己无封回写仍是「迁链封印空」，不是串桥码。
    r无 = client.post("/回写源", json={"桥号": 桥2}).json()
    assert r无["错码"] == "迁链封印空"

    # 两桥链各自单边忙，任何一条都不双忙；拉起核验禁双忙。
    报告 = client.post("/迁域拉起核验").json()
    assert 报告["禁双忙"] is True
    日志码 = {r["错码"] for r in client.get("/迁写日志").json() if r["错码"]}
    assert "邻桥封印禁串" in 日志码

    # 桥1 持本桥封印回写依旧绿，证明闸没有被串用误锁。
    准1 = client.post("/回写源", json={"桥号": 桥1, "封印号": s1}).json()
    assert 准1["ok"] is True and 准1["封印号"] == s1


def test_再迁须新迁链封印号(造忙链):
    client = 造忙链["client"]
    桥号 = 造忙链["桥号"]

    s1 = client.post("/桥迁域", json={"桥号": 桥号}).json()
    assert s1["源域"] == "域甲" and s1["目标域"] == "域乙"
    封1 = s1["封印号"]

    # 再迁：桥已在域乙，默认翻回域甲；必须发新封印号。
    再 = client.post("/桥迁域", json={"桥号": 桥号}).json()
    assert 再["ok"] is True
    封2 = 再["封印号"]
    assert 封2 and 封2 != 封1
    assert 再["源域"] == "域乙" and 再["目标域"] == "域甲"
    assert 再["封印串"] == f"域乙|域甲|{桥号}"

    # /再迁 独立键（与 /回写源 拆开）再来一次，又是新号，方向翻回域乙。
    三 = client.post("/再迁", json={"桥号": 桥号}).json()
    封3 = 三["封印号"]
    assert 封3 != 封2 and 封3 != 封1
    assert 三["源域"] == "域甲" and 三["目标域"] == "域乙"

    册 = client.get("/迁徙册").json()
    assert [r["封印号"] for r in 册] == [封3, 封2, 封1]  # 新的在前
    当前 = [r for r in 册 if r["态"] == "成"]
    assert len(当前) == 1 and 当前[0]["封印号"] == 封3
    assert {r["态"] for r in 册} == {"成", "旧"}

    桥行 = next(b for b in client.get("/桥盘台").json() if b["桥号"] == 桥号)
    assert 桥行["所属域"] == "域乙" and 桥行["桥域前缀"] == "域乙"
    缆行 = next(x for x in client.get("/挂缆单").json() if x["缆号"] == 造忙链["缆号"])
    assert 缆行["域号"] == "域乙" and 缆行["态"] == "忙"


def test_坏封印样张回翻被拒(造忙链):
    import pytest

    from app.modules import 桥迁域闸 as 闸
    from app.modules.桥纽栈 import 桥纽异常

    client = 造忙链["client"]
    桥号 = 造忙链["桥号"]
    with pytest.raises(桥纽异常):
        闸.解封印样张("域甲|域乙")  # 缺第三字段
    # HTTP 层坏样张按「迁链封印空」红，而不是 500。
    r = client.post("/回写源", json={"桥号": 桥号, "封印串": "只有两段"})
    assert r.status_code == 200
    assert r.json()["ok"] is False
    assert r.json()["错码"] == "迁链封印空"
