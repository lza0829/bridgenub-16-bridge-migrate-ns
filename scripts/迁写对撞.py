#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""迁写对撞：桥迁域迁徙线程 与 源口回写线程 交错对撞演练。

场景（题 16 / 桥迁域闸）：
  标准样张链：域甲建桥、挂忙缆（源忙），域乙空。
  A 段：1 个迁徙线程执行 桥迁域（甲→乙，发迁链封印），
        N 个回写线程持「空封印栏」(封印号="") 反复回写源口 ——
        所有无封回写必须红（错码 迁链封印空，日志键 src-ns-ghost），
        败方不得把源域假忙点亮；
  B 段：1 个再迁线程连续翻域（每次必须新封印号），
        M 个持当前封印的回写线程对撞，另加核验线程反复拉起核验；
  全程采样桥链双忙；收尾断言：
        桥域前缀 == 当前域 == 挂缆域号；源侧 0 忙、目标侧 1+ 忙；
        无任何时刻双忙；拉起核验禁双忙。

直接运行（进程内多线程 + 临时 SQLite，仅依赖标准库与本仓 backend）：
    python3 scripts/迁写对撞.py
    python3 scripts/迁写对撞.py --writers 12 --rounds 25 --cycles 4
对已启动的服务做 HTTP 对撞：
    python3 scripts/迁写对撞.py --http http://127.0.0.1:12700

退出码 0 表示全部对撞不变量成立；非 0 表示有违例（并打印明细）。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

# ---- 定位 backend 包（脚本可能位于 <root>/scripts 或 <root>/backend/scripts）----
本文件 = Path(__file__).resolve()
候选后端 = [
    本文件.parents[1] / "backend",
    本文件.parents[1],
    本文件.parents[2] / "backend",
]
后端目录 = next((p for p in 候选后端 if (p / "app" / "main.py").exists()), None)
if 后端目录 is None:
    print("找不到 backend/app，请在仓库内运行本脚本", file=sys.stderr)
    sys.exit(2)
sys.path.insert(0, str(后端目录))

# 数据目录必须在导入 app.db 之前设定。
临时库目录 = Path(tempfile.mkdtemp(prefix="br-mig-duizhuang-"))
os.environ.setdefault("数据目录", str(临时库目录))


def 找仓根() -> Path:
    for p in (本文件.parents[1], 后端目录.parent, 后端目录, 本文件.parents[2]):
        if (p / "fixtures" / "预置域.json").exists():
            return p
    return 后端目录.parent


仓根 = 找仓根()
os.environ.setdefault("预置目录", str(仓根 / "fixtures"))

from app.db import 连接  # noqa: E402
from app.modules import 桥纽栈, 桥迁域闸 as 闸  # noqa: E402

# 对撞的证据落在报告 JSON 与迁写日志表；控制台只保留脚本自己的摘要，
# 避免 160 条 src-ns-ghost WARNING 刷屏（日志记录本身仍在库中可查）。
import logging  # noqa: E402

logging.getLogger("bridgenub").setLevel(logging.CRITICAL)

日志键鬼 = 闸.日志键_源鬼忙


class 对撞失败(Exception):
    pass


def 断言(cond, msg, 失败列表):
    if not cond:
        失败列表.append(msg)
        print(f"[违例] {msg}")


# ---------------------------------------------------------------------------
# 进程内直连模式
# ---------------------------------------------------------------------------
def 造样链() -> dict:
    c = 连接()
    try:
        桥纽栈.初始化(c)
        闸.初始化(c)
        桥纽栈.演示清台(c)
        桥纽栈.演示成对(c)
        br = 桥纽栈.演示建桥(c, "域甲")
        cab = 桥纽栈.挂缆入桥(c, br["桥号"], "")
        桥纽栈.占忙点(c, cab["缆号"])
        return {"桥号": br["桥号"], "缆号": cab["缆号"]}
    finally:
        c.close()


def 采样双忙(桥号: str, 停止: threading.Event, 统计: dict, 间隔: float = 0.002):
    """对撞期间反复读桥链灯态，抓到任何一瞬双忙即留证。"""
    while not 停止.is_set():
        c = 连接()
        try:
            统计["轮"] += 1
            核 = 闸.桥链核(c, 桥号)
            if 核.get("双忙"):
                统计["双忙"] += 1
                统计["瞬间"].append({"源忙": 核["源忙"], "目标忙": 核["目标忙"]})
        except Exception as e:  # 并发写锁等瞬时异常不算双忙，但记录
            统计["异常"] += 1
            if len(统计["异常明细"]) < 3:
                统计["异常明细"].append(repr(e))
        finally:
            c.close()
        停止.wait(间隔)


def 跑进程内(args) -> dict:
    样 = 造样链()
    桥号 = 样["桥号"]
    失败: list[str] = []
    采样统计 = {"轮": 0, "双忙": 0, "异常": 0, "瞬间": [], "异常明细": []}
    采样停 = threading.Event()
    采样线程 = threading.Thread(target=采样双忙, args=(桥号, 采样停, 采样统计), daemon=True)
    采样线程.start()

    报告 = {"模式": "进程内线程对撞", "桥号": 桥号, "A段": {}, "B段": {}}

    # ---- A 段：一次迁徙 vs N 个空封印回写红风暴 ----
    a_barrier = threading.Barrier(args.writers + 1)
    mig_a: list[dict] = []
    write_a: list[dict] = []
    锁记 = threading.Lock()

    def 迁徙A():
        a_barrier.wait()
        c = 连接()
        try:
            r = 闸.桥迁域(c, 桥号=桥号)
            with 锁记:
                mig_a.append(r)
        except Exception as e:
            with 锁记:
                mig_a.append({"ok": False, "异常": repr(e)})
        finally:
            c.close()

    def 鬼写A(i: int):
        a_barrier.wait()
        c = 连接()
        try:
            for _ in range(args.rounds):
                r = 闸.回写源(c, 桥号=桥号, 封印号="")  # 显式空封印栏
                with 锁记:
                    write_a.append(r)
                time.sleep(0.0005)
        finally:
            c.close()

    ts = [threading.Thread(target=迁徙A, name="迁徙A")]
    ts += [threading.Thread(target=鬼写A, args=(i,), name=f"鬼写{i}") for i in range(args.writers)]
    t0 = time.time()
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout=60)
    报告["A段"]["耗时秒"] = round(time.time() - t0, 3)
    报告["A段"]["迁徙结果数"] = len(mig_a)
    报告["A段"]["迁徙成功数"] = sum(1 for r in mig_a if r.get("ok"))
    报告["A段"]["回写调用数"] = len(write_a)
    红数 = sum(1 for r in write_a if r.get("ok") is False and r.get("错码") == 闸.错码_封印空)
    鬼键数 = sum(1 for r in write_a if r.get("日志键") == 日志键鬼)
    报告["A段"]["红_迁链封印空"] = 红数
    报告["A段"]["带src-ns-ghost键"] = 鬼键数
    断言(len(mig_a) == 1 and mig_a[0].get("ok") is True, f"A段迁徙应恰好成功1次: {mig_a}", 失败)
    断言(len(write_a) == args.writers * args.rounds, "A段回写调用数不符", 失败)
    断言(红数 == len(write_a), f"A段所有空封回写必须红且错码={闸.错码_封印空}: {红数}/{len(write_a)}", 失败)
    断言(鬼键数 == len(write_a), "A段每个红回写都必须带日志键 src-ns-ghost", 失败)
    首封 = mig_a[0].get("封印号") if mig_a else None
    报告["A段"]["首封印号"] = 首封

    # A 段收尾不变量
    c = 连接()
    try:
        桥域 = c.execute("SELECT 所属域 FROM 桥盘台 WHERE 桥号=?", (桥号,)).fetchone()[0]
        缆 = c.execute("SELECT 域号,态 FROM 挂缆单 WHERE 缆号=?", (样["缆号"],)).fetchone()
        源忙 = 闸.忙缆数(c, "域甲", 桥号)
        目忙 = 闸.忙缆数(c, "域乙", 桥号)
        鬼日志 = c.execute("SELECT COUNT(*) FROM 迁写日志 WHERE 键=?", (日志键鬼,)).fetchone()[0]
        核验A = 闸.拉起核验(c)
    finally:
        c.close()
    报告["A段"]["收尾"] = {"桥域": 桥域, "缆域态": [缆["域号"], 缆["态"]], "源忙缆": 源忙, "目标忙缆": 目忙, "src-ns-ghost日志": 鬼日志, "核验": {"禁双忙": 核验A["禁双忙"], "收口数": len(核验A["收口"])}}
    断言(桥域 == "域乙", f"A段后桥域前缀应=域乙，实={桥域}", 失败)
    断言((缆["域号"], 缆["态"]) == ("域乙", "忙"), "A段后挂缆应改挂域乙且仍忙", 失败)
    断言((源忙, 目忙) == (0, 1), f"A段后应源0忙目标1忙，实=({源忙},{目忙})", 失败)
    断言(鬼日志 >= len(write_a), f"src-ns-ghost 日志数应≥红回写数: {鬼日志}", 失败)
    断言(核验A["禁双忙"] is True, "A段拉起核验报双忙", 失败)

    # ---- B 段：再迁新封 与 持封回写 + 核验 对撞 ----
    b_barrier = threading.Barrier(args.writers + 2)
    remig_b: list[dict] = []
    write_b: list[dict] = []
    核验_b: list[dict] = []

    def 再迁B():
        b_barrier.wait()
        cc = 连接()
        try:
            for _ in range(args.cycles):
                r = 闸.桥迁域(cc, 桥号=桥号)  # 方向自动翻转，每次新号
                with 锁记:
                    remig_b.append(r)
        except Exception as e:
            remig_b.append({"ok": False, "异常": repr(e)})
        finally:
            cc.close()

    def 持封写B(i: int):
        b_barrier.wait()
        cc = 连接()
        try:
            for _ in range(args.rounds):
                r = 闸.回写源(cc, 桥号=桥号)  # 不带凭证键 -> 碰册上当前成封
                with 锁记:
                    write_b.append(r)
                time.sleep(0.0005)
        finally:
            cc.close()

    def 核验B():
        b_barrier.wait()
        for _ in range(6):
            cc = 连接()
            try:
                核验_b.append(闸.拉起核验(cc))
            finally:
                cc.close()
            time.sleep(0.01)

    tb = [threading.Thread(target=再迁B, name="再迁B"), threading.Thread(target=核验B, name="核验B")]
    tb += [threading.Thread(target=持封写B, args=(i,), name=f"持封写{i}") for i in range(args.writers)]
    t0 = time.time()
    for t in tb:
        t.start()
    for t in tb:
        t.join(timeout=90)
    报告["B段"]["耗时秒"] = round(time.time() - t0, 3)
    报告["B段"]["再迁数"] = len(remig_b)
    报告["B段"]["再迁成功数"] = sum(1 for r in remig_b if r.get("ok"))
    报告["B段"]["持封回写数"] = len(write_b)
    绿b = sum(1 for r in write_b if r.get("ok") is True and r.get("碰封印"))
    报告["B段"]["碰封绿数"] = 绿b
    报告["B段"]["并发核验轮数"] = len(核验_b)
    断言(len(remig_b) == args.cycles and all(r.get("ok") for r in remig_b), "B段再迁应全部成功", 失败)
    封号序列 = [r["封印号"] for r in remig_b if r.get("ok")]
    断言(len(set(封号序列)) == len(封号序列), "再迁必须每次签发新封印号（B段内去重失败）", 失败)
    断言(首封 not in 封号序列, "再迁封印号不得复用首迁封印号", 失败)
    断言(绿b == len(write_b), f"B段持当前封回写应全部绿: {绿b}/{len(write_b)}", 失败)
    断言(all(h.get("禁双忙") for h in 核验_b), "B段并发核验出现双忙", 失败)

    采样停.set()
    采样线程.join(timeout=5)
    断言(采样统计["双忙"] == 0, f"对撞全程出现双忙瞬间 {采样统计['瞬间'][:3]}", 失败)

    # B 段最终一致性（以册上最新成封为准）
    c = 连接()
    try:
        册 = 闸.列迁徙册(c)
        成 = [r for r in 册 if r["态"] == "成"]
        桥域 = c.execute("SELECT 所属域 FROM 桥盘台 WHERE 桥号=?", (桥号,)).fetchone()[0]
        缆域 = c.execute("SELECT 域号 FROM 挂缆单 WHERE 缆号=?", (样["缆号"],)).fetchone()[0]
        最新封 = 成[0] if 成 else None  # 列迁徙册已按时间倒序
        源忙 = 闸.忙缆数(c, 最新封["源域"] if 最新封 else "域甲", 桥号)
        目忙 = 闸.忙缆数(c, 最新封["目标域"] if 最新封 else "域乙", 桥号)
        终核 = 闸.桥链核(c, 桥号)
    finally:
        c.close()
    报告["B段"]["收尾"] = {
        "册行数": len(册), "成封数": len(成),
        "最新封印号": 最新封["封印号"] if 最新封 else None,
        "最新方向": f"{最新封['源域']}->{最新封['目标域']}" if 最新封 else None,
        "桥域前缀": 桥域, "挂缆域号": 缆域,
        "源忙": 源忙, "目标忙": 目忙, "核双忙": 终核["双忙"],
    }
    断言(len(成) == 1, f"最终应恰有1条成封，实={len(成)}", 失败)
    断言(最新封 is not None and 最新封["目标域"] == 桥域 == 缆域,
         f"最终桥域前缀/挂缆域号/封印目标须一致: 封目={最新封['目标域'] if 最新封 else None} 桥={桥域} 缆={缆域}", 失败)
    断言(not 终核["双忙"] and (源忙, 目忙) in [(0, 1)], f"最终须单边忙(0,1)且无双忙: ({源忙},{目忙}) 双忙={终核['双忙']}", 失败)

    报告["全程双忙采样"] = {
        "轮询样本": 采样统计["轮"],
        "双忙瞬间": 采样统计["双忙"],
        "读取异常": 采样统计["异常"],
        "异常明细": 采样统计["异常明细"],
    }
    报告["结论"] = "通过" if not 失败 else "失败"
    报告["违例"] = 失败
    return 报告


# ---------------------------------------------------------------------------
# HTTP 对撞模式（对着已运行的 uvicorn 跑同样的编排）
# ---------------------------------------------------------------------------
class Http客户端:
    def __init__(self, base: str):
        self.base = base.rstrip("/")

    def _req(self, method: str, path: str, body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        # 中文路径段须 percent-encode，http.client 才不会按 ascii 编码请求行。
        if "?" in path:
            路径部分, 查询部分 = path.split("?", 1)
            安全路径 = urllib.parse.quote(路径部分, safe="/") + "?" + 查询部分
        else:
            安全路径 = urllib.parse.quote(path, safe="/")
        req = urllib.request.Request(
            self.base + 安全路径, data=data, method=method,
            headers={"Content-Type": "application/json; charset=utf-8"},
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                t = r.read().decode("utf-8")
                return json.loads(t) if t else {}
        except urllib.error.HTTPError as e:
            t = e.read().decode("utf-8", "replace")
            try:
                return json.loads(t)
            except Exception:
                return {"ok": False, "detail": t, "status": e.code}

    def post(self, path, body=None):
        return self._req("POST", path, body or {})

    def get(self, path):
        return self._req("GET", path)


def 跑http(args) -> dict:
    cli = Http客户端(args.http)
    失败: list[str] = []
    # 造样链
    cli.post("/演示清台")
    cli.post("/演示成对")
    br = cli.post("/演示建桥", {"域号": "域甲"})
    cab = cli.post("/挂缆入桥", {"桥号": br["桥号"]})
    cli.post("/占忙点", {"缆号": cab["缆号"]})
    桥号, 缆号 = br["桥号"], cab["缆号"]

    barrier = threading.Barrier(args.writers + 1)
    mig: list[dict] = []
    writes: list[dict] = []
    lock = threading.Lock()

    def 迁():
        barrier.wait()
        r = cli.post("/桥迁域", {"桥号": 桥号})
        with lock:
            mig.append(r)

    def 写(i):
        barrier.wait()
        for _ in range(args.rounds):
            r = cli.post("/回写源", {"桥号": 桥号, "封印号": ""})
            with lock:
                writes.append(r)

    ts = [threading.Thread(target=迁)] + [threading.Thread(target=写, args=(i,)) for i in range(args.writers)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout=120)

    红 = sum(1 for r in writes if r.get("ok") is False and r.get("错码") == 闸.错码_封印空)
    断言(len(mig) == 1 and mig[0].get("ok"), f"HTTP A段迁徙失败: {mig}", 失败)
    断言(红 == len(writes), f"HTTP A段红回写 {红}/{len(writes)}", 失败)

    核 = cli.get("/桥纽核")
    断言(核["迁域"]["桥域前缀"] == "域乙", "HTTP 迁后桥域前缀非域乙", 失败)
    断言(核["迁域"]["双忙"] is False, "HTTP 桥纽核报双忙", 失败)
    核验 = cli.post("/迁域拉起核验", {})
    断言(核验.get("禁双忙") is True, "HTTP 拉起核验双忙", 失败)

    # B 段再迁新号
    封号 = []
    for _ in range(args.cycles):
        r = cli.post("/桥迁域", {"桥号": 桥号})
        断言(r.get("ok"), f"HTTP 再迁失败: {r}", 失败)
        if r.get("封印号"):
            封号.append(r["封印号"])
    断言(len(set(封号)) == len(封号) == args.cycles, "HTTP 再迁封印号未换新", 失败)
    册 = cli.get("/迁徙册")
    成 = [r for r in 册 if r["态"] == "成"]
    断言(len(成) == 1, "HTTP 最终成封不唯一", 失败)
    return {"模式": "HTTP 对撞", "桥号": 桥号, "A段": {"回写数": len(writes), "红数": 红}, "B段": {"再迁封印": 封号}, "结论": "通过" if not 失败 else "失败", "违例": 失败}


def main() -> int:
    ap = argparse.ArgumentParser(description="桥迁域 迁写对撞")
    ap.add_argument("--writers", type=int, default=8, help="回写线程数（默认8）")
    ap.add_argument("--rounds", type=int, default=20, help="每线程回写轮数（默认20）")
    ap.add_argument("--cycles", type=int, default=3, help="B段再迁次数（默认3）")
    ap.add_argument("--http", default="", help="对已运行服务做 HTTP 对撞，如 http://127.0.0.1:12700")
    ap.add_argument("--out", default="", help="报告 JSON 输出路径（默认临时目录）")
    args = ap.parse_args()

    print("=" * 72)
    print("桥迁域 · 迁写对撞（迁徙线程 × 源口回写线程，败方不得双忙）")
    print(f"参数: writers={args.writers} rounds={args.rounds} cycles={args.cycles} "
          f"模式={'HTTP ' + args.http if args.http else '进程内'}")
    print("=" * 72)

    try:
        报告 = 跑http(args) if args.http else 跑进程内(args)
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"[脚本异常] {e}", file=sys.stderr)
        return 2

    out = Path(args.out) if args.out else Path(临时库目录) / "迁写对撞报告.json"
    out.write_text(json.dumps(报告, ensure_ascii=False, indent=2), encoding="utf-8")

    if not args.http:
        a = 报告["A段"]
        print(f"A段 迁徙成功 {a['迁徙成功数']}/{a['迁徙结果数']}；"
              f"空封回写 {a['红_迁链封印空']}/{a['回写调用数']} 红（错码 {闸.错码_封印空}）；"
              f"src-ns-ghost 键 {a['带src-ns-ghost键']}")
        print(f"A段收尾 {json.dumps(a['收尾'], ensure_ascii=False)}")
        b = 报告["B段"]
        print(f"B段 再迁成功 {b['再迁成功数']}/{b['再迁数']}（新封印号）；"
              f"持封回写绿 {b['碰封绿数']}/{b['持封回写数']}；并发核验 {b['并发核验轮数']} 轮")
        print(f"B段收尾 {json.dumps(b['收尾'], ensure_ascii=False)}")
        print(f"全程双忙采样：{报告['全程双忙采样']['轮询样本']} 轮询，"
              f"双忙瞬间 {报告['全程双忙采样']['双忙瞬间']}，读取异常 {报告['全程双忙采样']['读取异常']}")
    else:
        print(json.dumps({k: v for k, v in 报告.items() if k != "违例"}, ensure_ascii=False, indent=2))

    print(f"报告已写：{out}")
    if 报告["结论"] == "通过":
        print("✅ 迁写对撞通过：交错失败皆闭，败方未引发双忙，封印链路一致。")
        return 0
    print("❌ 迁写对撞失败，违例：")
    for x in 报告["违例"]:
        print(" -", x)
    return 1


if __name__ == "__main__":
    sys.exit(main())
