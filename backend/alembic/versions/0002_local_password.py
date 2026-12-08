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

注意：0001 是「按当前 ORM 模型 create_all」的基线迁移，意味着在**全新库**上
建表时 password_hash 已随模型一起建出来，本 revision 的 add_column 会撞
DuplicateColumn。所以这里先查 information_schema 再决定是否加列 ——
全新库跳过、存量库补列，两种路径都收敛到同一个 schema。
"""
import sqlalchemy as sa
from alembic import op

revision: str = "0002_local_password"
down_revision: str | None = "0001_initial"
branch_labels: str | list[str] | None = None
depends_on: str | list[str] | None = None

COLUMN = "password_hash"
TABLE = "rbac_users"


def _column_exists() -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return COLUMN in {c["name"] for c in insp.get_columns(TABLE)}


def upgrade() -> None:
    # 002 之前的老库：表已存在但没有该列，补上；全新库：0001 已建好，直接跳过
    if _column_exists():
        return
    with op.batch_alter_table(TABLE) as batch:
        batch.add_column(sa.Column(COLUMN, sa.String(length=256), nullable=True))


def downgrade() -> None:
    if not _column_exists():
        return
    with op.batch_alter_table(TABLE) as batch:
        batch.drop_column(COLUMN)