import React, { useEffect, useState } from "react";
import { 取 } from "../api.js";
import Table from "../Table.jsx";

export default function 网域袋() {
  const [rows, setRows] = useState([]);
  const [错, set错] = useState("");
  useEffect(() => {
    取("/网域袋").then(setRows).catch((e) => set错(String(e.message || e)));
  }, []);
  return (
    <div className="卡">
      <h2>网域袋</h2>
      <p>网络命名空间入册；桥迁域后源域占用清空亮绿灯（空闲），目标域接桥挂缆亮洋红灯（忙），两色分色。</p>
      {错 && <p className="错">{错}</p>}
      <div className="灯排">
        {rows.map((r) => (
          <div className="灯牌" key={r.域号}>
            <span className={`灯 ${r.灯态 === "忙" ? "灯目忙" : "灯源空"}`} style={{ background: r.灯色 }} />
            <div className="灯文">
              <b>{r.域号} · {r.名}</b>
              <span className={r.灯态 === "忙" ? "讯红" : "讯绿"}>
                {r.灯态}（桥 {r.桥数 ?? "—"} / 在挂缆 {r.在挂缆 ?? "—"} / 忙缆 {r.忙缆 ?? "—"}）
              </span>
            </div>
          </div>
        ))}
      </div>
      <Table rows={rows} />
    </div>
  );
}
