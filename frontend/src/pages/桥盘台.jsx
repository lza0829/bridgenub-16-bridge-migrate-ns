import React, { useEffect, useState } from "react";
import { 取, 发 } from "../api.js";
import Table from "../Table.jsx";

export default function 桥盘台() {
  const [rows, setRows] = useState([]);
  const [错, set错] = useState("");
  const [讯, set讯] = useState({ kind: "", text: "" });
  const 刷新 = async () => {
    set错("");
    try { setRows(await 取("/桥盘台")); } catch (e) { set错(String(e.message || e)); }
  };
  useEffect(() => { 刷新(); }, []);
  const 跑 = async (fn, 文案) => {
    set错(""); set讯({ kind: "", text: "" });
    try {
      const d = await fn();
      if (d && d.ok === false) set讯({ kind: "红", text: `红：${d.错码 || "闸拒"}` });
      else set讯({ kind: "绿", text: typeof 文案 === "function" ? 文案(d) : 文案 });
      await 刷新();
    } catch (e) { set错(String(e.message || e)); }
  };
  return (
    <div className="卡">
      <h2>桥盘台</h2>
      <p>在指定网域建桥；桥迁域后所属域与桥域前缀改挂目标域，迁链封印号随读投影列示（封印权威通道在迁徙册，桥表不双写）。</p>
      <div className="钮行">
        <button className="主" onClick={() => 跑(() => 发("/演示建桥", { 域号: "域甲" }), "已在域甲建桥")}>演示建桥（域甲）</button>
        <button className="次主" onClick={() => 跑(() => 发("/桥迁域", {}), (d) => `桥迁域成：${d.源域}→${d.目标域}，前缀=${d.桥域前缀}，封印=${d.封印号}`)}>桥迁域</button>
        <button onClick={() => 跑(() => 发("/回写源", { 封印号: "" }), "空封回写")}>回写源·空封（应红）</button>
        <button onClick={刷新}>刷新</button>
      </div>
      {错 && <p className="错">{错}</p>}
      {讯.text && <p className={讯.kind === "红" ? "讯红" : "讯绿"}>{讯.text}</p>}
      <Table rows={rows} />
    </div>
  );
}
