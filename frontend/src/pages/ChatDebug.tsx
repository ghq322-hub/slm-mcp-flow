// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useState } from "react";
import { api } from "../lib/api";
import { streamPost } from "../lib/sse";
import type { TaskEvent } from "../types";

export function ChatDebug() {
  const [query, setQuery] = useState("");
  const [taskId, setTaskId] = useState("");
  const [serverId, setServerId] = useState("1");
  const [userId, setUserId] = useState("");
  const [events, setEvents] = useState<TaskEvent[]>([]);
  const [error, setError] = useState("");
  const [running, setRunning] = useState(false);

  const run = async () => {
    setError("");
    setEvents([]);
    setRunning(true);
    await streamPost(
      "/api/tasks/run",
      {
        user_query: query,
        mcp_server_id: Number(serverId),
        task_id: taskId || undefined,
        user_id: userId || undefined,
      },
      (ev) => {
        setEvents((prev) => [...prev, ev]);
        if (ev.type === "done" && ev.task_id) setTaskId(ev.task_id);
      },
      (err) => setError(err),
      userId ? { "X-User-Id": userId } : undefined
    );
    setRunning(false);
  };

  const resume = async () => {
    setError("");
    try {
      const { data } = await api.get(`/tasks/${taskId}/resume`);
      setEvents([{ type: "state", state: data }]);
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? String(e));
    }
  };

  return (
    <div className="p-6 space-y-4">
      <h2 className="text-xl font-bold">Agent 调试对话</h2>
      <div className="grid grid-cols-4 gap-3">
        <input placeholder="task_id（留空新建）" value={taskId} onChange={(e) => setTaskId(e.target.value)} />
        <input placeholder="MCP Server ID" value={serverId} onChange={(e) => setServerId(e.target.value)} />
        <input placeholder="用户 ID（RBAC）" value={userId} onChange={(e) => setUserId(e.target.value)} />
        <input placeholder="输入提问" value={query} onChange={(e) => setQuery(e.target.value)} />
      </div>
      <div className="flex gap-3">
        <button onClick={run} disabled={running} className="bg-blue-600 text-white rounded px-3 py-2">
          {running ? "运行中…" : "发送 / 新建任务"}
        </button>
        <button onClick={resume} className="border rounded px-3 py-2">仅恢复快照</button>
      </div>
      {error && <div className="text-red-600 text-sm">{error}</div>}
      <pre className="bg-gray-50 p-3 rounded text-xs overflow-auto max-h-96">
        {JSON.stringify(events, null, 2)}
      </pre>
    </div>
  );
}
