// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { QuotaOverride, QuotaSnapshot, UsageRecord, UsageSummary } from "../types";

export function UsageReport() {
  const [summary, setSummary] = useState<UsageSummary | null>(null);
  const [records, setRecords] = useState<UsageRecord[]>([]);
  const [quota, setQuota] = useState<QuotaSnapshot | null>(null);
  const [groupBy, setGroupBy] = useState<"day" | "user" | "tool">("day");
  const [override, setOverride] = useState<QuotaOverride | null>(null);
  const [callsInput, setCallsInput] = useState("");
  const [tokensInput, setTokensInput] = useState("");
  const [rateInput, setRateInput] = useState("");

  const fillOverride = (o: QuotaOverride | null) => {
    setOverride(o);
    setCallsInput(o?.daily_calls == null ? "" : String(o.daily_calls));
    setTokensInput(o?.daily_tokens == null ? "" : String(o.daily_tokens));
    setRateInput(o?.rate_per_minute == null ? "" : String(o.rate_per_minute));
  };

  const load = async () => {
    const [s, r, q, o] = await Promise.all([
      api.get<UsageSummary>("/usage/summary", { params: { group_by: groupBy } }),
      api.get<UsageRecord[]>("/usage/records", { params: { limit: 100 } }),
      api.get<QuotaSnapshot>("/usage/quota"),
      api.get<QuotaOverride[]>("/quota/overrides"),
    ]);
    setSummary(s.data);
    setRecords(r.data);
    setQuota(q.data);
    fillOverride(o.data[0] ?? null);
  };

  const toLimit = (v: string): number | null => (v.trim() === "" ? null : Number(v));

  const saveOverride = async () => {
    const body = {
      daily_calls: toLimit(callsInput),
      daily_tokens: toLimit(tokensInput),
      rate_per_minute: toLimit(rateInput),
    };
    const res = await api.put<QuotaOverride>("/quota/overrides", body);
    fillOverride(res.data);
    await load();
  };

  const clearOverride = async () => {
    if (!override) return;
    await api.delete(`/quota/overrides/${override.tenant_id}`);
    fillOverride(null);
    await load();
  };

  useEffect(() => {
    load().catch(() => undefined);
  }, [groupBy]);

  const fmtLimit = (v: number) => (v < 0 ? "不限" : String(v));

  return (
    <div className="p-6 space-y-6">
      <h2 className="text-xl font-bold">成本与用量报表</h2>

      <div className="grid grid-cols-4 gap-4">
        <div className="border rounded p-4">
          <div className="text-sm text-gray-500">记录数</div>
          <div className="text-2xl font-bold">{summary?.total_records ?? 0}</div>
        </div>
        <div className="border rounded p-4">
          <div className="text-sm text-gray-500">输入 tokens</div>
          <div className="text-2xl font-bold">{summary?.total_prompt_tokens ?? 0}</div>
        </div>
        <div className="border rounded p-4">
          <div className="text-sm text-gray-500">输出 tokens</div>
          <div className="text-2xl font-bold">{summary?.total_completion_tokens ?? 0}</div>
        </div>
        <div className="border rounded p-4">
          <div className="text-sm text-gray-500">总成本</div>
          <div className="text-2xl font-bold">¥{summary?.total_cost ?? "0"}</div>
        </div>
      </div>

      {quota && (
        <div className="border rounded p-4 space-y-2">
          <div className="font-semibold">当日配额（{quota.date}）</div>
          <div className="grid grid-cols-2 gap-4 text-sm">
            <div>
              调用次数：已用 {quota.used.calls} / 上限 {fmtLimit(quota.limits.daily_calls)}
              （剩余 {fmtLimit(quota.remaining.calls)}）
            </div>
            <div>
              Token 总量：已用 {quota.used.tokens} / 上限 {fmtLimit(quota.limits.daily_tokens)}
              （剩余 {fmtLimit(quota.remaining.tokens)}）
            </div>
          </div>
        </div>
      )}

      <div className="border rounded p-4 space-y-3">
        <div className="font-semibold">租户配额覆盖</div>
        <p className="text-xs text-gray-500">留空表示继承全局默认；-1 表示不限。仅作用于当前租户。</p>
        <div className="grid grid-cols-3 gap-4 text-sm">
          <label className="space-y-1">
            <span className="text-gray-500">每日调用上限</span>
            <input
              type="number"
              value={callsInput}
              onChange={(e) => setCallsInput(e.target.value)}
              className="border rounded px-2 py-1 w-full"
            />
          </label>
          <label className="space-y-1">
            <span className="text-gray-500">每日 Token 上限</span>
            <input
              type="number"
              value={tokensInput}
              onChange={(e) => setTokensInput(e.target.value)}
              className="border rounded px-2 py-1 w-full"
            />
          </label>
          <label className="space-y-1">
            <span className="text-gray-500">每分钟请求上限</span>
            <input
              type="number"
              value={rateInput}
              onChange={(e) => setRateInput(e.target.value)}
              className="border rounded px-2 py-1 w-full"
            />
          </label>
        </div>
        <div className="flex gap-2">
          <button onClick={saveOverride} className="border rounded px-3 py-1 hover:bg-gray-50">
            保存覆盖
          </button>
          {override && (
            <button onClick={clearOverride} className="border rounded px-3 py-1 hover:bg-gray-50">
              清除覆盖（继承全局）
            </button>
          )}
        </div>
      </div>

      <div className="flex items-center gap-3">
        <span>分组维度</span>
        <select value={groupBy} onChange={(e) => setGroupBy(e.target.value as any)}>
          <option value="day">按天</option>
          <option value="user">按用户</option>
          <option value="tool">按工具/模型</option>
        </select>
      </div>

      <table className="w-full text-sm border-collapse">
        <thead>
          <tr>
            <th className="border p-2">分组</th>
            <th className="border p-2">tokens</th>
            <th className="border p-2">成本</th>
          </tr>
        </thead>
        <tbody>
          {(summary?.by_group ?? []).map((g) => (
            <tr key={g.key}>
              <td className="border p-2">{g.key}</td>
              <td className="border p-2">{g.total_tokens}</td>
              <td className="border p-2">¥{g.cost}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h3 className="font-semibold">最近明细</h3>
      <table className="w-full text-sm border-collapse">
        <thead>
          <tr>
            <th className="border p-2">时间</th>
            <th className="border p-2">用户</th>
            <th className="border p-2">模型/工具</th>
            <th className="border p-2">输入</th>
            <th className="border p-2">输出</th>
            <th className="border p-2">成本</th>
          </tr>
        </thead>
        <tbody>
          {records.map((r) => (
            <tr key={r.id}>
              <td className="border p-2">{r.created_at}</td>
              <td className="border p-2">{r.user_id ?? "-"}</td>
              <td className="border p-2">{r.tool_name ?? r.model}</td>
              <td className="border p-2">{r.prompt_tokens}</td>
              <td className="border p-2">{r.completion_tokens}</td>
              <td className="border p-2">¥{r.cost}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
