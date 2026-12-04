import React, { useEffect, useState } from "react";
import { 取, 发 } from "../api.js";
import Table from "../Table.jsx";

function 灯牌({ 标题, 态, 灯类, 色值 }) {
  return (
    <div className="灯牌">
      <span className={`灯 ${灯类}`} style={色值 ? { background: 色值 } : undefined} />
      <div className="灯文">
        <b>{标题}</b>
        <span className={态 === "忙" ? "讯红" : "讯绿"}>{态}</span>
      </div>
    </div>
  );
}

export default function 桥迁域() {
  const [核, set核] = useState(null);
  const [册, set册] = useState([]);
  const [讯, set讯] = useState({ kind: "", text: "" });
  const [忙, set忙] = useState(false);

  const 刷新 = async () => {
    try {
      const [h, r] = await Promise.all([取("/桥纽核"), 取("/迁徙册")]);
      set核(h);
      set册(r);
    } catch (e) {
      set讯({ kind: "红", text: String(e.message || e) });
    }
  };

  useEffect(() => {
    刷新();
  }, []);

  const 跑 = async (fn, 成功文案) => {
    set忙(true);
    set讯({ kind: "", text: "" });
    try {
      const d = await fn();
      if (d && d.ok === false) {
        set讯({ kind: "红", text: `红：${d.错码 || "闸拒"}${d.日志键 ? `（日志键 ${d.日志键}）` : ""}` });
      } else if (成功文案) {
        set讯({ kind: "绿", text: typeof 成功文案 === "function" ? 成功文案(d) : 成功文案 });
      }
      await 刷新();
    } catch (e) {
      set讯({ kind: "红", text: String(e.message || e) });
    } finally {
      set忙(false);
    }
  };

  const 迁域块 = 核?.迁域 || {};
  const 当前封 = 册.find((r) => r.态 === "成") || null;

  return (
    <div className="卡">
      <h2>桥迁域闸</h2>
      <p>源桥连同挂缆自域甲迁至域乙：源忙目标空可迁；迁徙交出迁链封印（源域｜目标域｜桥号｜封印号），回写源与再迁都要碰封；半截迁徙拉起禁双忙。</p>

      <div className="灯排">
        <灯牌
          标题={`源域 ${迁域块.源域 || "域甲"}`}
          态={迁域块.源灯态 || "空闲"}
          灯类={迁域块.源忙 ? "灯源忙" : "灯源空"}
          色值={迁域块.源灯色}
        />
        <div className="灯箭">迁 →</div>
        <灯牌
          标题={`目标域 ${迁域块.目标域 || "域乙"}`}
          态={迁域块.目标灯态 || "空闲"}
          灯类={迁域块.目标忙 ? "灯目忙" : "灯目闲"}
          色值={迁域块.目标灯色}
        />
      </div>
      <p className="灯注">目标忙灯（洋红）与源空闲灯（绿）严格分色；任一桥链源忙且目标忙即双忙，拉起核验收口。</p>

      <div className="钮行">
        <button className="主" disabled={忙} onClick={() => 跑(async () => {
          await 发("/演示清台", {});
          await 发("/演示成对", {});
          const br = await 发("/演示建桥", { 域号: "域甲" });
          const cab = await 发("/挂缆入桥", { 桥号: br.桥号 });
          await 发("/占忙点", { 缆号: cab.缆号 });
          return { ok: true };
        }, "样张链已造：域甲源桥 + 忙缆，域乙空")}>造样链（甲忙乙空）</button>
        <button className="次主" disabled={忙} onClick={() => 跑(() => 发("/桥迁域", {}), (d) => `迁成：${d.源域}→${d.目标域}，封印号 ${d.封印号}；桥域前缀=${d.桥域前缀}`)}>桥迁域 甲→乙</button>
        <button disabled={忙} onClick={() => 跑(() => 发("/回写源", { 封印号: "" }), "不应出现")}>回写源·空封印栏（应红）</button>
        <button disabled={忙} onClick={() => 跑(() => 发("/回写源", {}), (d) => `回写源碰封通过：${d.封印号}`)}>回写源·碰当前封（应绿）</button>
        <button disabled={忙 || !当前封} onClick={() => 跑(() => 发("/抽迁链封印", { 封印号: 当前封?.封印号 || "" }), "迁链封印已抽走，封印栏归空")}>抽迁链封印</button>
        <button disabled={忙} onClick={() => 跑(() => 发("/迁域拉起核验", {}), (d) => `拉起核验：禁双忙=${d.禁双忙}，收口 ${d.收口.length} 条`)}>拉起核验（禁双忙）</button>
        <button onClick={刷新}>刷新</button>
      </div>

      {讯.text && <p className={讯.kind === "红" ? "讯红" : "讯绿"}>{讯.text}</p>}

      <div className="封卡">
        <h3>迁链封印（迁徙册唯一通道）</h3>
        <div className="格">
          <div className="项"><span>源域</span><b>{迁域块.源域 || "—"}</b></div>
          <div className="项"><span>目标域</span><b>{迁域块.目标域 || "—"}</b></div>
          <div className="项"><span>桥号</span><b>{迁域块.桥号 || "—"}</b></div>
          <div className="项"><span>封印号</span><b>{迁域块.封印号 || "无（封印栏空）"}</b></div>
          <div className="项"><span>迁链封印有无</span><b>{迁域块.迁链封印有无 ? "有" : "无"}</b></div>
          <div className="项"><span>桥域前缀</span><b>{迁域块.桥域前缀 || "—"}</b></div>
        </div>
        <p className="样张串">样张串联（三字段可回翻）：<code>{迁域块.封印串 || "域甲|域乙|桥号"}</code></p>
        {迁域块.双忙 && <p className="讯红">警告：该桥链双忙，需拉起收口。</p>}
      </div>

      <h3 style={{ marginTop: 18 }}>迁徙册</h3>
      <Table rows={册} />
    </div>
  );
}
