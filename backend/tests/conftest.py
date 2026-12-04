"""桥迁域闸三组验收测试的共享夹具与造链助手。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

后端目录 = Path(__file__).resolve().parent.parent
仓库根 = 后端目录.parent
if str(后端目录) not in sys.path:
    sys.path.insert(0, str(后端目录))

# 料袋 / 预置域默认指向仓库 fixtures（docker 内由 预置目录 环境变量覆盖）。
os.environ.setdefault("预置目录", str(仓库根 / "fixtures"))


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """每个用例一个临时库，并完整初始化（含桥迁域闸表与拉起核验）。"""
    monkeypatch.setenv("数据目录", str(tmp_path))
    import app.db as dbmod

    dbmod.数据目录 = Path(tmp_path)
    dbmod.库路径 = Path(tmp_path) / "桥纽.db"
    from app import seed

    seed.初始化库()
    from app.main import app

    with TestClient(app) as tc:
        yield tc


@pytest.fixture()
def 造忙链(client):
    """清台 -> 成对(域甲<->域乙) -> 域甲建桥 -> 挂甲端缆 -> 占忙。

    返回 client 与各号，构成「源忙目标空」的标准样张。
    """
    client.post("/演示清台")
    pair = client.post("/演示成对").json()
    br = client.post("/演示建桥", json={"域号": "域甲"}).json()
    cable = client.post("/挂缆入桥", json={"桥号": br["桥号"]}).json()
    busy = client.post("/占忙点", json={"缆号": cable["缆号"]}).json()
    assert busy["态"] == "忙"
    return {
        "client": client,
        "对号": pair["对号"],
        "甲端": pair["甲端"],
        "乙端": pair["乙端"],
        "桥号": br["桥号"],
        "缆号": cable["缆号"],
        "口名": cable["口名"],
    }


def 直连库(tmp_path: Path):
    """测试内直接开连接做半截造样 / 落库断言。"""
    import sqlite3

    c = sqlite3.connect(tmp_path / "桥纽.db")
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    return c
