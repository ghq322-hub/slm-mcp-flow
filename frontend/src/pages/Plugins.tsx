// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import { useCallback, useEffect, useState } from "react";
import { Alert, Card, Empty, Space, Spin, Table, Tag, Typography } from "antd";
import type { ColumnsType } from "antd/es/table";
import { api } from "../lib/api";
import type { PluginInfo, PluginRegistry } from "../types";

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
    void load();
  }, [load]);

  if (error) return <Alert type="error" showIcon message="插件列表加载失败" description={error} />;
  if (!data)
    return (
      <Space style={{ padding: 24 }}>
        <Spin /> <Typography.Text type="secondary">加载中…</Typography.Text>
      </Space>
    );

  const validatorColumns: ColumnsType<PluginInfo> = [
    { title: "校验器名称", dataIndex: "name", render: (v: string) => <Typography.Text code>{v}</Typography.Text> },
  ];

  const strategyColumns: ColumnsType<PluginInfo> = [
    { title: "策略名称", dataIndex: "name", render: (v: string) => <Typography.Text code>{v}</Typography.Text> },
    {
      title: "是否默认",
      dataIndex: "default",
      width: 120,
      render: (v?: boolean) => (v ? <Tag color="green">默认</Tag> : <Tag>否</Tag>),
    },
  ];

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card size="small" title={`自定义工具校验器（${data.validators.length}）`}>
        {data.validators.length === 0 ? (
          <Empty
            image={Empty.PRESENTED_IMAGE_SIMPLE}
            description="暂无全局注册的自定义校验器；内置白名单与 RBAC 校验始终生效"
          />
        ) : (
          <Table<PluginInfo>
            rowKey="name"
            size="small"
            columns={validatorColumns}
            dataSource={data.validators}
            pagination={false}
          />
        )}
      </Card>

      <Card
        size="small"
        title={`成本策略（${data.cost_strategies.length}）`}
        extra={
          <Space size={6}>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              当前默认
            </Typography.Text>
            <Typography.Text code>{data.default_strategy}</Typography.Text>
          </Space>
        }
      >
        {data.cost_strategies.length === 0 ? (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无注册的自定义成本策略，使用内置默认按单价计价" />
        ) : (
          <Table<PluginInfo>
            rowKey="name"
            size="small"
            columns={strategyColumns}
            dataSource={data.cost_strategies}
            pagination={false}
          />
        )}
      </Card>

      <Card size="small" title="扩展接入方式（代码级）">
        <Space direction="vertical" size={8}>
          <Typography.Paragraph style={{ marginBottom: 0 }}>
            校验器：实现 <Typography.Text code>ToolValidator</Typography.Text> 协议（
            <Typography.Text code>name</Typography.Text> + <Typography.Text code>validate(ctx)</Typography.Text>），
            调用 <Typography.Text code>register_validator(...)</Typography.Text> 注册；校验不通过抛{" "}
            <Typography.Text code>PermissionError / ValueError</Typography.Text>。
          </Typography.Paragraph>
          <Typography.Paragraph style={{ marginBottom: 0 }}>
            成本策略：实现 <Typography.Text code>CostStrategy</Typography.Text> 协议（
            <Typography.Text code>name</Typography.Text> +{" "}
            <Typography.Text code>calc(prompt_tokens, completion_tokens, context)</Typography.Text>），调用{" "}
            <Typography.Text code>register_cost_strategy(..., default=True)</Typography.Text> 设为默认。
          </Typography.Paragraph>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            插件为进程内代码级扩展，本页仅展示已注册项，不提供在线动态写入。
          </Typography.Text>
        </Space>
      </Card>
    </Space>
  );
}