import React, { useEffect, useState } from "react";
import { 取 } from "../api.js";

function 小灯({ 忙, 色 }) {
  return <span className={`灯 ${忙 ? "灯目忙" : "灯源空"}`} style={色 ? { background: 色 } : undefined} />;
}

export default function 桥纽核() {
  const [核, set核] = useState(null);
  const [错, set错] = useState("");
  const 刷新 = async () => {
    set错("");
    try { set核(await 取("/桥纽核")); } catch (e) { set错(String(e.message || e)); }
  };
  useEffect(() => { 刷新(); }, []);
  const 迁 = 核?.迁域 || null;
  return (
    <div className="卡">
      <h2>桥纽核</h2>
      <p>域 / 对端 / 桥 / 挂缆同票核对；桥迁域闸同吐源域、目标域、迁链封印有无、桥域前缀。</p>
      <div className="钮行"><button className="主" onClick={刷新}>再核</button></div>
      {错 && <p className="错">{错}</p>}
      {核 && (
        <>
          <p className={核.核对位 === "通过" ? "过" : "漂"}>核对位：{核.核对位}</p>
          {核.问题?.length > 0 && (
            <ul>{核.问题.map((x, i) => <li key={i}>{x}</li>)}</ul>
          )}

          {迁 && !迁.核对异常 && (
            <div className="封卡">
              <h3>迁域核</h3>
              <div className="灯排">
                <div className="灯牌">
                  <小灯 忙={!!迁.源忙} 色={迁.源灯色} />
                  <div className="灯文"><b>源域：{迁.源域}</b><span className={迁.源忙 ? "讯红" : "讯绿"}>{迁.源灯态}</span></div>
                </div>
                <div className="灯箭">迁 →</div>
                <div className="灯牌">
                  <小灯 忙={!!迁.目标忙} 色={迁.目标灯色} />
                  <div className="灯文"><b>目标域：{迁.目标域}</b><span className={迁.目标忙 ? "讯红" : "讯绿"}>{迁.目标灯态}</span></div>
                </div>
              </div>
              <div className="格" style={{ marginTop: 12 }}>
                <div className="项"><span>源域</span><b>{迁.源域 || "—"}</b></div>
                <div className="项"><span>目标域</span><b>{迁.目标域 || "—"}</b></div>
                <div className="项"><span>迁链封印有无</span><b>{迁.迁链封印有无 ? "有" : "无"}</b></div>
                <div className="项"><span>桥域前缀</span><b>{迁.桥域前缀 || "—"}</b></div>
                <div className="项"><span>封印号</span><b>{迁.封印号 || "空"}</b></div>
                <div className="项"><span>桥号</span><b>{迁.桥号 || "—"}</b></div>
              </div>
              {迁.封印串 && <p className="样张串">迁链封印样张：<code>{迁.封印串}</code>（域甲｜域乙｜桥，三字段可回翻）</p>}
              {迁.双忙 && <p className="讯红">双忙违例：源域与目标域同时亮忙，须拉起收口。</p>}
            </div>
          )}

          <div className="格" style={{ marginTop: 12 }}>
            {Object.entries(核.总览 || {}).map(([k, v]) => (
              <div className="项" key={k}><span>{k}</span><b>{v}</b></div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
