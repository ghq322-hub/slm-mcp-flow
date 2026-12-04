// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";
import type { PluginRegistry } from "../types";

export function Plugins() {
  const [data, setData] = useState<PluginRegistry | null>(null);
  const [error, setError] = useState<string>("");

  const load = useCallback(async () => {
    try {
      const r = await api.get<PluginRegistry>("/plugins");
      setData(r.data);
      setError("");
    } catch (e: any) {
      setError(e?.message ?? "加载失败");
    }
  }, []);

  useEffect(() => {
    load().catch(() => undefined);
  }, [load]);

  if (error) return <div className="p-6 text-red-600">插件列表加载失败：{error}</div>;
  if (!data) return <div className="p-6">加载中…</div>;

  return (
    <div className="p-6 space-y-6">
      <h2 className="text-xl font-bold">插件体系</h2>

      <section>
        <h3 className="font-semibold mb-2">自定义工具校验器</h3>
        {data.validators.length === 0 ? (
          <p className="text-sm text-gray-500">暂无全局注册的自定义校验器；内置白名单与 RBAC 校验始终生效。</p>
        ) : (
          <table className="w-full text-sm border-collapse">
            <thead>
              <tr>
                <th className="border p-2 text-left">校验器名称</th>
              </tr>
            </thead>
            <tbody>
              {data.validators.map((v) => (
                <tr key={v.name}>
                  <td className="border p-2 font-mono text-xs">{v.name}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section>
        <h3 className="font-semibold mb-2">成本策略</h3>
        <p className="text-sm text-gray-500 mb-2">当前默认策略：<span className="font-mono text-xs">{data.default_strategy}</span></p>
        {data.cost_strategies.length === 0 ? (
          <p className="text-sm text-gray-500">暂无注册的自定义成本策略，使用内置默认按单价计价。</p>
        ) : (
          <table className="w-full text-sm border-collapse">
            <thead>
              <tr>
                <th className="border p-2 text-left">策略名称</th>
                <th className="border p-2 text-left">是否默认</th>
              </tr>
            </thead>
            <tbody>
              {data.cost_strategies.map((s) => (
                <tr key={s.name}>
                  <td className="border p-2 font-mono text-xs">{s.name}</td>
                  <td className="border p-2">{s.default ? "是" : "否"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section className="text-xs text-gray-600 space-y-1">
        <h3 className="font-semibold text-sm text-gray-800">扩展接入方式（代码级）</h3>
        <p>校验器：实现 <span className="font-mono">ToolValidator</span> 协议（<span className="font-mono">name</span> + <span className="font-mono">validate(ctx)</span>），调用 <span className="font-mono">register_validator(...)</span> 注册；校验不通过抛 <span className="font-mono">PermissionError / ValueError</span>。</p>
        <p>成本策略：实现 <span className="font-mono">CostStrategy</span> 协议（<span className="font-mono">name</span> + <span className="font-mono">calc(prompt_tokens, completion_tokens, context)</span>），调用 <span className="font-mono">register_cost_strategy(..., default=True)</span> 设为默认。</p>
        <p className="text-gray-500">插件为进程内代码级扩展，本页仅展示已注册项，不提供在线动态写入。</p>
      </section>
    </div>
  );
}
