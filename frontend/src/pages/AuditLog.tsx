// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { AuditRow } from "../types";

export function AuditLogPage() {
  const [logs, setLogs] = useState<AuditRow[]>([]);

  const load = async () => {
    const { data } = await api.get<AuditRow[]>("/audit/logs");
    setLogs(data);
  };

  useEffect(() => {
    load().catch(() => undefined);
  }, []);

  return (
    <div className="p-6">
      <h2 className="text-xl font-bold mb-4">审计日志</h2>
      <table className="w-full border-collapse text-sm">
        <thead>
          <tr>
            <th className="border p-2">ID</th>
            <th className="border p-2">类型</th>
            <th className="border p-2">工具</th>
            <th className="border p-2">状态</th>
            <th className="border p-2">时间</th>
            <th className="border p-2">详情（已脱敏）</th>
          </tr>
        </thead>
        <tbody>
          {logs.map((row) => (
            <tr key={row.id}>
              <td className="border p-2">{row.id}</td>
              <td className="border p-2">{row.kind}</td>
              <td className="border p-2">{row.tool_name ?? "-"}</td>
              <td className="border p-2">{row.status}</td>
              <td className="border p-2">{row.created_at}</td>
              <td className="border p-2">
                <pre className="text-xs max-h-32 overflow-auto">
                  {JSON.stringify(row.payload, null, 2)}
                </pre>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
