// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";
import type { EnterpriseFeatures, EnterpriseFeature } from "../types";

const FEATURE_LABELS: Record<string, string> = {
  sla: "企业级 SLA",
  ha_cluster: "高可用集群",
  external_sso: "外部 SSO 增强",
  support_plan: "专属技术支持",
};

export function Enterprise() {
  const [data, setData] = useState<EnterpriseFeatures | null>(null);
  const [error, setError] = useState<string>("");

  const load = useCallback(async () => {
    try {
      const r = await api.get<EnterpriseFeatures>("/enterprise/features");
      setData(r.data);
      setError("");
    } catch (e: any) {
      setError(e?.message ?? "加载失败");
    }
  }, []);

  useEffect(() => {
    load().catch(() => undefined);
  }, [load]);

  if (error) return <div className="p-6 text-red-600">企业版状态加载失败：{error}</div>;
  if (!data) return <div className="p-6">加载中…</div>;

  const entries = Object.entries(data.features) as [string, EnterpriseFeature][];

  return (
    <div className="p-6 space-y-6">
      <h2 className="text-xl font-bold">企业版能力状态</h2>

      <section className="flex items-center gap-4 text-sm">
        <span className="border rounded px-3 py-1">
          版本：{data.edition === "enterprise" ? "企业版" : "社区开源版"}
        </span>
        <span className="border rounded px-3 py-1">
          闭源扩展：{data.enterprise_extension_loaded ? `已加载（${data.enterprise_package}）` : "未加载（社区兜底）"}
        </span>
      </section>

      <section>
        <h3 className="font-semibold mb-2">能力清单</h3>
        <table className="w-full text-sm border-collapse">
          <thead>
            <tr>
              <th className="border p-2 text-left">能力</th>
              <th className="border p-2 text-left">说明</th>
              <th className="border p-2 text-left">状态</th>
              <th className="border p-2 text-left">归属</th>
              <th className="border p-2 text-left">配置项</th>
            </tr>
          </thead>
          <tbody>
            {entries.map(([key, f]) => (
              <tr key={key}>
                <td className="border p-2">{FEATURE_LABELS[key] ?? key}</td>
                <td className="border p-2">{f.description}</td>
                <td className="border p-2">{f.enabled ? "已启用" : "未启用"}</td>
                <td className="border p-2">{f.edition === "enterprise" ? "企业版" : "开源版"}</td>
                <td className="border p-2 font-mono text-xs">{f.setting}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <p className="text-xs text-gray-500">
        专属技术支持为商业授权项，不包含在开源代码内；企业增强实现随闭源扩展包交付。
      </p>
    </div>
  );
}
