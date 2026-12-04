# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""initial baseline

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-04

基线迁移：按当前 ORM 模型建出全部表。后续模型结构改动必须新增增量 revision，
不要手改本文件；回滚命令见运维手册 `alembic downgrade -1`。
"""
from alembic import op

from slm_mcp_flow.db.session import Base

# 导入模型，确保表注册到 Base.metadata
import slm_mcp_flow.db.models  # noqa: F401

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | list[str] | None = None
depends_on: str | list[str] | None = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
