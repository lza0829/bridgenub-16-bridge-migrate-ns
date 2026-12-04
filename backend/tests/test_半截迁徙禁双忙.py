# -*- coding: utf-8 -*-
"""题 16 验收三：半截迁徙禁双忙（本文件可单独 pytest 运行且全绿）。

构造两种半截态（封印已写、迁徙改挂未完成）：
1. 封印已写但源未空，且目标侧也被点出忙缆 —— 源忙 + 目标忙 = 双忙；
2. 桥已改挂目标、挂缆仍留在源域 —— 目标未挂链。

拉起核验（服务启动 seed 或 POST /迁域拉起核验）必须按封印方向收口，
收口后任一桥链都不得双忙，桥纽核回到通过。
"""
from __future__ import annotations

import sqlite3

import pytest

from app.modules import 桥纽栈, 桥迁域闸 as 闸


def _插半截封印(c, 桥号: str, 源域: str = "域甲", 目标域: str = "域乙", 态: str = "成") -> str:
    封号 = 闸.新封印号()
    册号 = 闸.新桥册号()
    串 = 闸.编封印样张(源域, 目标域, 桥号)
    c.execute(
        "INSERT INTO 迁徙册(册号,封印号,桥号,源域,目标域,封印串,态,迁徙时,收口时) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (册号, 封号, 桥号, 源域, 目标域, 串, 态, 闸.现在(), ""),
    )
    c.commit()
    return 封号


def _开裸库(path):
    c = sqlite3.connect(path)
    c.row_factory = sqlite3.Row
    return c


def test_半截双忙_拉起收口后禁双忙(造忙链, tmp_path):
    client = 造忙链["client"]
    桥号 = 造忙链["桥号"]
    缆号 = 造忙链["缆号"]
    乙端 = 造忙链["乙端"]

    # 直接造半截：封印已写；桥与原缆仍在源域甲（源未空）；
    # 目标侧再挂一条同桥忙缆（用活对乙端，避免主核另报口不在对）。
    from app.db import 连接

    c = 连接()
    try:
        _插半截封印(c, 桥号)
        c.execute(
            "INSERT INTO 挂缆单(缆号,口名,桥号,域号,态,挂时) VALUES(?,?,?,?,?,?)",
            ("缆-half-target", 乙端, 桥号, "域乙", "忙", 闸.现在()),
        )
        c.commit()
        源忙前 = c.execute(
            "SELECT COUNT(*) FROM 挂缆单 WHERE 桥号=? AND 域号='域甲' AND 态='忙'", (桥号,)
        ).fetchone()[0]
        目忙前 = c.execute(
            "SELECT COUNT(*) FROM 挂缆单 WHERE 桥号=? AND 域号='域乙' AND 态='忙'", (桥号,)
        ).fetchone()[0]
        assert (源忙前, 目忙前) == (1, 1)  # 造样确实双忙
    finally:
        c.close()

    # 修前桥纽核：迁域块报双忙，核对位漂移。
    核前 = client.get("/桥纽核").json()
    assert 核前["迁域"]["双忙"] is True
    assert 核前["核对位"] == "漂移"
    assert any("半截迁徙" in x or "双忙" in x for x in 核前["问题"])

    # 拉起核验收口。
    报告 = client.post("/迁域拉起核验").json()
    assert 报告["双忙_修前"] is True
    assert 报告["双忙"] is False
    assert 报告["禁双忙"] is True
    assert len(报告["收口"]) == 1
    assert "双忙" in 报告["收口"][0]["情形"]

    # 收口后硬不变量：该桥链忙缆只可能在封印目标侧（域乙），源侧清空。
    c = 连接()
    try:
        分布 = dict(
            c.execute(
                "SELECT 域号, COUNT(*) FROM 挂缆单 WHERE 桥号=? AND 态='忙' GROUP BY 域号",
                (桥号,),
            ).fetchall()
        )
        assert 分布.get("域甲", 0) == 0
        assert 分布.get("域乙", 0) == 2  # 原缆改挂 + 目标半截缆归并
        assert c.execute("SELECT 所属域 FROM 桥盘台 WHERE 桥号=?", (桥号,)).fetchone()[0] == "域乙"
        assert c.execute(
            "SELECT 态 FROM 迁徙册 WHERE 桥号=? ORDER BY 迁徙时 DESC, rowid DESC LIMIT 1",
            (桥号,),
        ).fetchone()[0] == "成"
        收口日志 = c.execute(
            "SELECT COUNT(*) FROM 迁写日志 WHERE 键=? AND 结果='绿'", (闸.日志键_收口,)
        ).fetchone()[0]
        assert 收口日志 >= 1
    finally:
        c.close()

    核后 = client.get("/桥纽核").json()
    assert 核后["核对位"] == "通过", 核后["问题"]
    assert 核后["迁域"]["双忙"] is False
    assert 核后["迁域"]["源忙"] is False
    assert 核后["迁域"]["目标忙"] is True
    assert 核后["迁域"]["桥域前缀"] == "域乙"


def test_封印写了目标未挂链_收口改挂(造忙链):
    client = 造忙链["client"]
    桥号 = 造忙链["桥号"]
    缆号 = 造忙链["缆号"]

    from app.db import 连接

    c = 连接()
    try:
        _插半截封印(c, 桥号)
        # 桥已改挂目标域，但挂缆还留在源域（目标未挂链）。
        c.execute("UPDATE 桥盘台 SET 所属域='域乙' WHERE 桥号=?", (桥号,))
        c.commit()
    finally:
        c.close()

    报告 = client.post("/迁域拉起核验").json()
    assert 报告["禁双忙"] is True
    assert len(报告["收口"]) == 1
    assert "目标未挂链" in 报告["收口"][0]["情形"]

    缆行 = next(x for x in client.get("/挂缆单").json() if x["缆号"] == 缆号)
    assert 缆行["域号"] == "域乙" and 缆行["态"] == "忙"
    核 = client.get("/桥纽核").json()
    assert 核["核对位"] == "通过", 核["问题"]
    assert 核["迁域"]["桥域前缀"] == "域乙"


def test_模拟服务再次拉起_半截在启动时收口(造忙链):
    client = 造忙链["client"]
    桥号 = 造忙链["桥号"]

    from app.db import 连接
    from app import seed

    c = 连接()
    try:
        _插半截封印(c, 桥号)
        c.execute(
            "INSERT INTO 挂缆单(缆号,口名,桥号,域号,态,挂时) VALUES(?,?,?,?,?,?)",
            ("缆-half-boot", 造忙链["乙端"], 桥号, "域乙", "忙", 闸.现在()),
        )
        c.commit()
    finally:
        c.close()

    # 重新执行初始化库 = 服务拉起；seed 末尾必须跑禁双忙核验。
    seed.初始化库()

    报告 = client.post("/迁域拉起核验").json()
    assert 报告["禁双忙"] is True
    assert 报告["收口"] == []  # 启动时已收口，再次核验无半截
    核 = client.get("/桥纽核").json()
    assert 核["迁域"]["双忙"] is False
    assert 核["核对位"] == "通过", 核["问题"]


def test_守卫模块直连最小双忙也收口(tmp_path):
    """不经过 HTTP / fixture，裸库直接验证拉起核验自身的禁双忙能力。"""
    db = tmp_path / "bare.db"
    c = _开裸库(db)
    try:
        桥纽栈.初始化(c)
        闸.初始化(c)
        ts = 闸.现在()
        c.execute(
            "INSERT INTO 网域袋(域号,名,态,入册时) VALUES(?,?,?,?)",
            ("域甲", "业务域甲", "活", ts),
        )
        c.execute(
            "INSERT INTO 网域袋(域号,名,态,入册时) VALUES(?,?,?,?)",
            ("域乙", "旁路域乙", "活", ts),
        )
        c.execute(
            "INSERT INTO 桥盘台(桥号,名,所属域,态,建时) VALUES(?,?,?,?,?)",
            ("桥-bare", "桥-域甲", "域甲", "开", ts),
        )
        c.execute(
            "INSERT INTO 挂缆单(缆号,口名,桥号,域号,态,挂时) VALUES(?,?,?,?,?,?)",
            ("缆-a", "veth-bare-a", "桥-bare", "域甲", "忙", ts),
        )
        c.execute(
            "INSERT INTO 挂缆单(缆号,口名,桥号,域号,态,挂时) VALUES(?,?,?,?,?,?)",
            ("缆-b", "veth-bare-b", "桥-bare", "域乙", "忙", ts),
        )
        _插半截封印(c, "桥-bare")

        报告 = 闸.拉起核验(c)
        assert 报告["双忙_修前"] is True
        assert 报告["双忙"] is False and 报告["禁双忙"] is True

        源忙 = c.execute(
            "SELECT COUNT(*) FROM 挂缆单 WHERE 桥号='桥-bare' AND 域号='域甲' AND 态='忙'"
        ).fetchone()[0]
        目忙 = c.execute(
            "SELECT COUNT(*) FROM 挂缆单 WHERE 桥号='桥-bare' AND 域号='域乙' AND 态='忙'"
        ).fetchone()[0]
        assert (源忙, 目忙) == (0, 2)
        assert c.execute("SELECT 所属域 FROM 桥盘台 WHERE 桥号='桥-bare'").fetchone()[0] == "域乙"
    finally:
        c.close()


def test_健康链不误报双忙(造忙链):
    """标准忙链（未迁）只有源侧忙，核验不得误判双忙。"""
    client = 造忙链["client"]
    报告 = client.post("/迁域拉起核验").json()
    assert 报告["禁双忙"] is True
    assert 报告["收口"] == []
    核 = client.get("/桥纽核").json()
    assert 核["迁域"]["双忙"] is False
    assert 核["核对位"] == "通过"
