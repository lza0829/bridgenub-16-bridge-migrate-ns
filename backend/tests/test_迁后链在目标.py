# -*- coding: utf-8 -*-
"""题 16 验收一：迁后链在目标。

覆盖：
- 料袋 br_mig_ok/ 与迁链封印样张 ``域甲|域乙|桥`` 三字段可回翻；
- 源忙目标空方可迁，迁徙成功交出（源域、目标域、桥号、封印号）；
- 挂缆改挂目标域、源域占用清空、桥域前缀等于域乙、目标忙源空闲；
- 迁链封印只走迁徙册一条通道，桥盘台不双写封印列；
- 桥纽核吐出源域 / 目标域 / 迁链封印有无 / 桥域前缀；
- 目标忙灯与源空闲灯分色（前端样式与页面接线）。
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from conftest import 仓库根

BAG_OK = 仓库根 / "fixtures" / "br_mig_ok"
BAG_SRC = 仓库根 / "fixtures" / "br_mig_src"
STYLES = 仓库根 / "frontend" / "src" / "styles.css"
MIG_PAGE = 仓库根 / "frontend" / "src" / "pages" / "桥迁域.jsx"


def test_料袋与样张就位且三字段可回翻():
    assert BAG_OK.is_dir(), "缺料袋 br_mig_ok/"
    assert BAG_SRC.is_dir(), "缺料袋 br_mig_src/"
    样张文本 = (BAG_OK / "封印样张.txt").read_text(encoding="utf-8").strip()
    源, 目, 桥 = 样张文本.split("|")
    assert (源, 目) == ("域甲", "域乙")
    assert 桥.startswith("桥-")
    # 串联回去必须逐字段相等（可回翻）
    assert f"{源}|{目}|{桥}" == 样张文本
    样例 = json.loads((BAG_OK / "迁徙样例.json").read_text(encoding="utf-8"))
    assert 样例["迁链封印样张"]["回翻"] == [源, 目, 桥]
    src样例 = json.loads((BAG_SRC / "源口回写样例.json").read_text(encoding="utf-8"))
    assert src样例["错码"] == "迁链封印空"
    assert src样例["日志键"] == "src-ns-ghost"
    assert (BAG_SRC / "空封印栏.txt").read_text(encoding="utf-8").strip() == "迁链封印空"


def test_样张编码回翻函数互逆():
    from app.modules.桥纽栈 import 桥纽异常
    from app.modules import 桥迁域闸 as 闸

    串 = 闸.编封印样张("域甲", "域乙", "桥-abc123")
    assert 串 == "域甲|域乙|桥-abc123"
    assert 闸.解封印样张(串) == ("域甲", "域乙", "桥-abc123")
    # 料袋 canonical 样张也能经同一函数回翻
    料 = 闸.读样张料袋()
    assert 料 is not None and 料[0] == "域甲" and 料[1] == "域乙" and 料[2].startswith("桥-")
    with pytest.raises(桥纽异常):
        闸.解封印样张("域甲|域乙")  # 缺字段不可回翻


def test_迁后链在目标_全链绿(造忙链, tmp_path):
    client = 造忙链["client"]
    桥号 = 造忙链["桥号"]
    缆号 = 造忙链["缆号"]

    # 迁前：核吐得出样张视角，封印栏空，桥域前缀仍是源域甲。
    核前 = client.get("/桥纽核").json()
    assert 核前["核对位"] == "通过"
    迁域前 = 核前["迁域"]
    assert 迁域前["源域"] == "域甲"
    assert 迁域前["目标域"] == "域乙"
    assert 迁域前["迁链封印有无"] is False
    assert 迁域前["桥域前缀"] == "域甲"

    # 源忙目标空：执行桥迁域（首迁 甲 -> 乙）。
    r = client.post("/桥迁域", json={"桥号": 桥号})
    assert r.status_code == 200, r.text
    迁 = r.json()
    assert 迁["ok"] is True and 迁["绿"] is True
    # 迁徙成功须交出迁链封印四字段。
    assert 迁["封印号"] and 迁["封印号"].startswith("封-")
    assert 迁["源域"] == "域甲"
    assert 迁["目标域"] == "域乙"
    assert 迁["桥号"] == 桥号
    assert 迁["封印"]["封印号"] == 迁["封印号"]
    assert 迁["封印"]["源域"] == "域甲"
    assert 迁["封印"]["目标域"] == "域乙"
    assert 迁["封印"]["桥号"] == 桥号
    # 样张串串联 域甲|域乙|桥号，可回翻且与响应一致。
    assert 迁["封印串"] == f"域甲|域乙|{桥号}"
    from app.modules import 桥迁域闸 as 闸

    assert 闸.解封印样张(迁["封印串"]) == ("域甲", "域乙", 桥号)
    assert 迁["桥域前缀"] == "域乙"

    # 桥盘台同改：桥改挂域乙，读投影带出当前封印。
    桥行 = next(b for b in client.get("/桥盘台").json() if b["桥号"] == 桥号)
    assert 桥行["所属域"] == "域乙"
    assert 桥行["桥域前缀"] == "域乙"
    assert 桥行["迁链封印有无"] is True
    assert 桥行["迁链封印号"] == 迁["封印号"]
    assert 桥行["迁链封印串"] == f"域甲|域乙|{桥号}"

    # 挂缆单同改：缆随桥改挂目标域，忙态保留（目标看着忙）。
    缆行 = next(x for x in client.get("/挂缆单").json() if x["缆号"] == 缆号)
    assert 缆行["桥号"] == 桥号
    assert 缆行["域号"] == "域乙"
    assert 缆行["态"] == "忙"

    # 网域袋同改：源域占用清空、灯空闲；目标域忙。
    域行 = {d["域号"]: d for d in client.get("/网域袋").json()}
    assert 域行["域甲"]["桥数"] == 0
    assert 域行["域甲"]["在挂缆"] == 0
    assert 域行["域甲"]["忙缆"] == 0
    assert 域行["域甲"]["灯态"] == "空闲"
    assert 域行["域乙"]["桥数"] == 1
    assert 域行["域乙"]["在挂缆"] == 1
    assert 域行["域乙"]["忙缆"] == 1
    assert 域行["域乙"]["灯态"] == "忙"

    # 桥纽核：四要素 + 源空目标忙 + 前缀对拍 + 无双重忙。
    核后 = client.get("/桥纽核").json()
    assert 核后["核对位"] == "通过", 核后["问题"]
    迁域后 = 核后["迁域"]
    assert 迁域后["源域"] == "域甲"
    assert 迁域后["目标域"] == "域乙"
    assert 迁域后["迁链封印有无"] is True
    assert 迁域后["桥域前缀"] == "域乙"  # 前缀对拍等于域乙
    assert 迁域后["源忙"] is False
    assert 迁域后["目标忙"] is True
    assert 迁域后["双忙"] is False
    assert 迁域后["源灯态"] == "空闲"
    assert 迁域后["目标灯态"] == "忙"
    assert 迁域后["源灯色"] != 迁域后["目标灯色"]

    # 迁徙册（唯一封印通道）有且仅有这条成封。
    册 = client.get("/迁徙册").json()
    assert len(册) == 1
    assert 册[0]["封印号"] == 迁["封印号"]
    assert 册[0]["态"] == "成"
    assert client.get("/迁链封印").json() == 册

    # 单通道铁律：桥盘台物理表不得双写封印列；封印只在迁徙册。
    db = tmp_path / "桥纽.db"
    con = sqlite3.connect(db)
    try:
        桥列 = [r[1] for r in con.execute("PRAGMA table_info(桥盘台)").fetchall()]
        assert "迁链封印号" not in 桥列 and "封印号" not in 桥列
        册列 = [r[1] for r in con.execute("PRAGMA table_info(迁徙册)").fetchall()]
        assert {"封印号", "源域", "目标域", "桥号", "封印串"} <= set(册列)
        封数 = con.execute("SELECT COUNT(*) FROM 迁徙册").fetchone()[0]
        assert 封数 == 1
        # 源侧（域甲）该桥链已无任何忙缆。
        源忙 = con.execute(
            "SELECT COUNT(*) FROM 挂缆单 WHERE 桥号=? AND 域号='域甲' AND 态='忙'",
            (桥号,),
        ).fetchone()[0]
        目忙 = con.execute(
            "SELECT COUNT(*) FROM 挂缆单 WHERE 桥号=? AND 域号='域乙' AND 态='忙'",
            (桥号,),
        ).fetchone()[0]
        assert (源忙, 目忙) == (0, 1)
    finally:
        con.close()


def test_灯色分色接进前端():
    css = STYLES.read_text(encoding="utf-8")
    page = MIG_PAGE.read_text(encoding="utf-8") if MIG_PAGE.exists() else ""
    # 源空闲灯绿、目标忙灯洋红/红，两个类色值不同。
    assert ".灯" in css and "灯源空" in css and "灯目忙" in css
    assert "#1a7a4c" in css  # 源空闲绿
    assert "#d6408f" in css or "#c0392b" in css  # 目标忙暖色
    assert "灯源空" in page and "灯目忙" in page
    # 桥纽核页必须吐迁域四要素。
    核页 = (仓库根 / "frontend" / "src" / "pages" / "桥纽核.jsx").read_text(encoding="utf-8")
    assert "迁域" in 核页 and "迁链封印有无" in 核页 and "桥域前缀" in 核页
