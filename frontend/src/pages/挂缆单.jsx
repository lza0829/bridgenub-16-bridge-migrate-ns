import React, { useEffect, useState } from "react";
import { 取, 发 } from "../api.js";
import Table from "../Table.jsx";

export default function 挂缆单() {
  const [rows, setRows] = useState([]);
  const [错, set错] = useState("");
  const 刷新 = async () => {
    set错("");
    try { setRows(await 取("/挂缆单")); } catch (e) { set错(String(e.message || e)); }
  };
  useEffect(() => { 刷新(); }, []);
  const 最新 = rows.find((r) => r.态 === "挂" || r.态 === "忙");
  // 按域汇总挂缆 / 忙缆：桥迁域后缆的域号改挂目标域，源域计数清空。
  const 域汇 = {};
  for (const r of rows) {
    if (r.态 === "卸") continue;
    const d = (域汇[r.域号] ||= { 挂: 0, 忙: 0 });
    d[r.态 === "忙" ? "忙" : "挂"] += 1;
  }
  return (
    <div className="卡">
      <h2>挂缆单</h2>
      <p>口挂入桥；占忙后再强拆应落拆缆账；桥迁域时挂缆随桥改挂目标域，源域占用清空。</p>
      <div className="钮行">
        <button className="主" onClick={async () => { try { await 发("/挂缆入桥", {}); await 刷新(); } catch (e) { set错(String(e.message || e)); } }}>挂缆入桥</button>
        <button className="次主" disabled={!最新} onClick={async () => { try { await 发("/占忙点", { 缆号: 最新.缆号 }); await 刷新(); } catch (e) { set错(String(e.message || e)); } }}>占忙点</button>
        <button disabled={!最新} onClick={async () => { try { await 发("/强拆挂缆", { 缆号: 最新.缆号 }); await 刷新(); } catch (e) { set错(String(e.message || e)); } }}>强拆</button>
        <button onClick={刷新}>刷新</button>
      </div>
      {错 && <p className="错">{错}</p>}
      <div className="灯排">
        {Object.entries(域汇).map(([域, v]) => {
          const 忙 = v.忙 > 0;
          return (
            <div className="灯牌" key={域}>
              <span className={`灯 ${忙 ? "灯目忙" : "灯源空"}`} />
              <div className="灯文">
                <b>{域}</b>
                <span className={忙 ? "讯红" : "讯绿"}>{忙 ? `忙缆 ${v.忙}` : "空闲"}（在挂 {v.挂 + v.忙}）</span>
              </div>
            </div>
          );
        })}
        {Object.keys(域汇).length === 0 && <p className="空">暂无在挂缆</p>}
      </div>
      <Table rows={rows} />
    </div>
  );
}
