// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { McpServer, McpTool } from "../types";

export function McpManage() {
  const [servers, setServers] = useState<McpServer[]>([]);
  const [toolsMap, setToolsMap] = useState<Record<number, McpTool[]>>({});
  const [name, setName] = useState("");
  const [transport, setTransport] = useState<"stdio" | "sse">("stdio");
  const [command, setCommand] = useState("");
  const [args, setArgs] = useState("");
  const [url, setUrl] = useState("");
  const [allowed, setAllowed] = useState("");
  const [error, setError] = useState("");

  const load = async () => {
    const { data } = await api.get<McpServer[]>("/mcp-servers");
    setServers(data);
  };

  useEffect(() => {
    load().catch((e) => setError(String(e)));
  }, []);

  const submit = async () => {
    setError("");
    const config =
      transport === "stdio"
        ? { command, args: args.split(",").map((s) => s.trim()).filter(Boolean), env: {} }
        : { url };
    const allowedTools = allowed
      ? allowed.split(",").map((s) => s.trim()).filter(Boolean)
      : null;
    try {
      await api.post("/mcp-servers", {
        name,
        transport_type: transport,
        config,
        allowed_tools: allowedTools,
      });
      setName("");
      setCommand("");
      setArgs("");
      setUrl("");
      setAllowed("");
      await load();
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? String(e));
    }
  };

  const loadTools = async (id: number) => {
    try {
      const { data } = await api.get<McpTool[]>(`/mcp-servers/${id}/tools`);
      setToolsMap((prev) => ({ ...prev, [id]: data }));
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? String(e));
    }
  };

  return (
    <div className="p-6 space-y-6">
      <h2 className="text-xl font-bold">MCP 服务管理</h2>

      <div className="border rounded p-4 grid grid-cols-2 gap-3">
        <input placeholder="名称" value={name} onChange={(e) => setName(e.target.value)} />
        <select value={transport} onChange={(e) => setTransport(e.target.value as "stdio" | "sse")}>
          <option value="stdio">stdio</option>
          <option value="sse">sse</option>
        </select>
        {transport === "stdio" ? (
          <>
            <input placeholder="命令，如 npx" value={command} onChange={(e) => setCommand(e.target.value)} />
            <input placeholder="参数，逗号分隔" value={args} onChange={(e) => setArgs(e.target.value)} />
          </>
        ) : (
          <input placeholder="SSE URL" value={url} onChange={(e) => setUrl(e.target.value)} />
        )}
        <input placeholder="工具白名单，逗号分隔（留空全放行）" value={allowed} onChange={(e) => setAllowed(e.target.value)} />
        <button onClick={submit} className="bg-blue-600 text-white rounded px-3 py-2">
          注册并连接
        </button>
      </div>

      {error && <div className="text-red-600 text-sm">{error}</div>}

      <table className="w-full border-collapse text-sm">
        <thead>
          <tr>
            <th className="border p-2">ID</th>
            <th className="border p-2">名称</th>
            <th className="border p-2">传输</th>
            <th className="border p-2">状态</th>
            <th className="border p-2">操作</th>
          </tr>
        </thead>
        <tbody>
          {servers.map((s) => (
            <tr key={s.id}>
              <td className="border p-2">{s.id}</td>
              <td className="border p-2">{s.name}</td>
              <td className="border p-2">{s.transport_type}</td>
              <td className="border p-2">{s.status}</td>
              <td className="border p-2">
                <button onClick={() => loadTools(s.id)}>查看工具</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {Object.entries(toolsMap).map(([sid, list]) => (
        <div key={sid} className="mt-4">
          <h3 className="font-semibold">Server {sid} 工具列表</h3>
          <pre className="bg-gray-50 p-3 rounded text-xs overflow-auto">
            {JSON.stringify(list, null, 2)}
          </pre>
        </div>
      ))}
    </div>
  );
}
