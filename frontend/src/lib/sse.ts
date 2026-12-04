// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import type { TaskEvent } from "../types";
import { getTenant } from "./tenant";
import { getToken } from "./auth";

/**
 * 通过 fetch ReadableStream 解析 POST SSE 流。
 * 后端返回 `data: {json}\n\n` 格式。
 */
export async function streamPost(
  url: string,
  body: unknown,
  onMessage: (event: TaskEvent) => void,
  onError?: (err: string) => void,
  headers?: Record<string, string>
): Promise<void> {
  try {
    const resp = await fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Tenant-Id": getTenant(),
        ...(getToken() ? { Authorization: `Bearer ${getToken()}` } : {}),
        ...(headers ?? {}),
      },
      body: JSON.stringify(body),
    });
    if (!resp.ok || !resp.body) {
      onError?.(`HTTP ${resp.status}`);
      return;
    }
    const reader = resp.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const chunks = buffer.split("\n\n");
      buffer = chunks.pop() ?? "";
      for (const chunk of chunks) {
        const line = chunk.trim();
        if (!line.startsWith("data:")) continue;
        const payload = line.slice(5).trim();
        try {
          onMessage(JSON.parse(payload) as TaskEvent);
        } catch {
          onError?.(`parse error: ${payload}`);
        }
      }
    }
  } catch (e) {
    onError?.(String(e));
  }
}
