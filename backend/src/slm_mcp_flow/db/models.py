# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, JSON, String, Text, func

from slm_mcp_flow.db.session import Base


class McpServer(Base):
    __tablename__ = "mcp_servers"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(String(64), nullable=False, default="default", index=True)
    name = Column(String(128), nullable=False)
    transport_type = Column(String(16), nullable=False)  # stdio / sse
    config = Column(JSON, nullable=False)
    allowed_tools = Column(JSON, nullable=True)  # MVP 简易白名单：工具名列表，null 表示全部放行
    status = Column(String(16), default="stopped")
    created_at = Column(DateTime, default=func.now())


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(String(64), nullable=False, default="default", index=True)
    kind = Column(String(32), nullable=False)  # mcp_tool_call / llm_call
    server_id = Column(Integer, nullable=True)
    tool_name = Column(String(128), nullable=True)
    user_id = Column(String(64), nullable=True)
    status = Column(String(16), nullable=False)  # started / success / error / degraded
    payload = Column(JSON, nullable=False)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=func.now())


# ---------- RBAC ----------

class RbacUser(Base):
    __tablename__ = "rbac_users"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(String(64), nullable=False, default="default", index=True)
    username = Column(String(64), nullable=False)
    display_name = Column(String(128), nullable=True)
    # 本地账号密码登录：PBKDF2 哈希串（pbkdf2_sha256$iter$salt$hash）。
    # 为 NULL 表示该用户只能走 OIDC/SSO，不允许密码登录。
    password_hash = Column(String(256), nullable=True)
    created_at = Column(DateTime, default=func.now())


class RbacRole(Base):
    __tablename__ = "rbac_roles"

    id = Column(Integer, primary_key=True)
    code = Column(String(32), nullable=False, unique=True)
    name = Column(String(128), nullable=False)


class RbacUserRole(Base):
    __tablename__ = "rbac_user_roles"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False)
    role_code = Column(String(32), nullable=False)


class RbacToolGrant(Base):
    __tablename__ = "rbac_tool_grants"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(String(64), nullable=False, default="default", index=True)
    role_code = Column(String(32), nullable=False)
    server_id = Column(Integer, nullable=True)  # null 表示全局授权
    tool_name = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=func.now())


# ---------- 成本计量 ----------

class UsageRecord(Base):
    __tablename__ = "usage_records"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(String(64), nullable=False, default="default", index=True)
    task_id = Column(String(64), nullable=True, index=True)
    user_id = Column(String(64), nullable=True, index=True)
    model = Column(String(64), nullable=True)
    kind = Column(String(16), nullable=False)  # llm / tool
    tool_name = Column(String(128), nullable=True)
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    cost = Column(Text, default="0")  # 十进制字符串，避免浮点误差
    created_at = Column(DateTime, default=func.now(), index=True)


# ---------- 工作流模板 ----------

class WorkflowTemplate(Base):
    __tablename__ = "workflow_templates"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(String(64), nullable=False, default="default", index=True)
    name = Column(String(128), nullable=False)
    description = Column(String(255), nullable=True)
    # definition: { "nodes": [...], "edges": [...] }，ReactFlow 结构
    definition = Column(JSON, nullable=False, default=dict)
    # 版本与发布状态：draft / published / archived；version 为同名工作流内自增版本号
    version = Column(Integer, nullable=False, default=1)
    status = Column(String(16), nullable=False, default="draft", index=True)
    # 灰度流量比例 0-100，仅 published 版本生效；按请求哈希落桶
    gray_percent = Column(Integer, nullable=False, default=0)
    published_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())


# ---------- SLA 指标与告警 ----------

class ToolMetric(Base):
    __tablename__ = "tool_metrics"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(String(64), nullable=False, default="default", index=True)
    server_id = Column(Integer, nullable=True, index=True)
    tool_name = Column(String(128), nullable=True, index=True)
    latency_ms = Column(Integer, default=0)
    # success / error / timeout / degraded / permission
    status = Column(String(16), nullable=False, index=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=func.now(), index=True)


class AlertRecord(Base):
    __tablename__ = "alert_records"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(String(64), nullable=False, default="default", index=True)
    level = Column(String(16), nullable=False, index=True)  # warn / critical
    source = Column(String(32), nullable=False, default="tool")
    server_id = Column(Integer, nullable=True)
    tool_name = Column(String(128), nullable=True)
    message = Column(Text, nullable=False)
    acknowledged = Column(Integer, default=0, index=True)
    created_at = Column(DateTime, default=func.now(), index=True)


# ---------- 租户配额覆盖 ----------

class TenantQuota(Base):
    """按租户覆盖全局默认配额；字段为 NULL 表示继承 settings 全局默认值。

    - daily_calls：每日任务调用次数上限，NULL 继承 QUOTA_DAILY_CALLS
    - daily_tokens：每日 token 总量上限，NULL 继承 QUOTA_DAILY_TOKENS
    - rate_per_minute：每分钟请求数上限，NULL 继承 RATE_LIMIT_PER_MINUTE
    - 取值 -1 同样表示不限。
    """

    __tablename__ = "tenant_quotas"

    id = Column(Integer, primary_key=True)
    tenant_id = Column(String(64), nullable=False, unique=True, index=True)
    daily_calls = Column(Integer, nullable=True)
    daily_tokens = Column(Integer, nullable=True)
    rate_per_minute = Column(Integer, nullable=True)
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
