// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";
import type { AlertRow, ToolMetricRow } from "../types";

export function Monitoring() {
  const [metrics, setMetrics] = useState<ToolMetricRow[]>([]);
  const [alerts, setAlerts] = useState<AlertRow[]>([]);
  const [onlyUnacked, setOnlyUnacked] = useState(false);

  const load = useCallback(async () => {
    const [m, a] = await Promise.all([
      api.get<ToolMetricRow[]>("/monitoring/metrics", { params: { limit: 100 } }),
      api.get<AlertRow[]>("/monitoring/alerts", { params: { limit: 100, only_unacked: onlyUnacked } }),
    ]);
    setMetrics(m.data);
    setAlerts(a.data);
  }, [onlyUnacked]);

  useEffect(() => {
    load().catch(() => undefined);
  }, [load]);

  const ack = async (id: number) => {
    await api.post(`/monitoring/alerts/${id}/ack`);
    load().catch(() => undefined);
  };

  return (
    <div className="p-6 space-y-6">
      <h2 className="text-xl font-bold">SLA 监控与告警</h2>

      <div className="flex items-center gap-3">
        <label className="text-sm flex items-center gap-1">
          <input
            type="checkbox"
            checked={onlyUnacked}
            onChange={(e) => setOnlyUnacked(e.target.checked)}
          />
          仅看未确认告警
        </label>
      </div>

      <section>
        <h3 className="font-semibold mb-2">告警记录</h3>
        <table className="w-full text-sm border-collapse">
          <thead>
            <tr>
              <th className="border p-2">级别</th>
              <th className="border p-2">工具</th>
              <th className="border p-2">内容</th>
              <th className="border p-2">时间</th>
              <th className="border p-2">状态</th>
              <th className="border p-2">操作</th>
            </tr>
          </thead>
          <tbody>
            {alerts.map((a) => (
              <tr key={a.id}>
                <td className="border p-2">{a.level}</td>
                <td className="border p-2">{a.tool_name ?? "-"}</td>
                <td className="border p-2">{a.message}</td>
                <td className="border p-2">{a.created_at}</td>
                <td className="border p-2">{a.acknowledged ? "已确认" : "未确认"}</td>
                <td className="border p-2">
                  {!a.acknowledged && (
                    <button onClick={() => ack(a.id)} className="border rounded px-2 py-1">
                      确认
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section>
        <h3 className="font-semibold mb-2">工具调用指标</h3>
        <table className="w-full text-sm border-collapse">
          <thead>
            <tr>
              <th className="border p-2">时间</th>
              <th className="border p-2">工具</th>
              <th className="border p-2">耗时(ms)</th>
              <th className="border p-2">状态</th>
              <th className="border p-2">错误</th>
            </tr>
          </thead>
          <tbody>
            {metrics.map((m) => (
              <tr key={m.id}>
                <td className="border p-2">{m.created_at}</td>
                <td className="border p-2">{m.tool_name ?? "-"}</td>
                <td className="border p-2">{m.latency_ms}</td>
                <td className="border p-2">{m.status}</td>
                <td className="border p-2">{m.error ?? "-"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
