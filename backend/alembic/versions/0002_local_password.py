# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""local password login

Revision ID: 0002_local_password
Revises: 0001_initial
Create Date: 2026-12-08

为 rbac_users 增加 password_hash：本地账号密码登录用。
已有行该列为 NULL —— 表示只能走 OIDC/SSO，不会被默认口令接管。
"""
import sqlalchemy as sa
from alembic import op

revision: str = "0002_local_password"
down_revision: str | None = "0001_initial"
branch_labels: str | list[str] | None = None
depends_on: str | list[str] | None = None


def upgrade() -> None:
    # batch_alter_table 兼容 SQLite（测试用）与 PostgreSQL
    with op.batch_alter_table("rbac_users") as batch:
        batch.add_column(sa.Column("password_hash", sa.String(length=256), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("rbac_users") as batch:
        batch.drop_column("password_hash")