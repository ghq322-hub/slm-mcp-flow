# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""集成测试共享夹具。

数据库：
- 提供 ``TEST_DATABASE_URL`` 时连接真实 PostgreSQL（表结构由 Alembic 迁移建好），
  每个用例开始前清空全部业务表；未提供时回退 SQLite 内存库，便于纯数据层用例离线运行。

Redis：
- 提供 ``TEST_REDIS_URL`` 时连接真实 Redis，用例结束后清空 ``slm_mcp_flow:*`` 键；
  未提供时依赖 Redis 的用例自动 skip。
"""
import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from slm_mcp_flow.db.session import Base

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
TEST_REDIS_URL = os.getenv("TEST_REDIS_URL")


@pytest.fixture()
def db_session():
    if TEST_DATABASE_URL:
        engine = create_engine(TEST_DATABASE_URL, future=True)
        # 清空业务表（按依赖逆序删除子表），保证用例间数据隔离
        with engine.begin() as conn:
            for table in reversed(Base.metadata.sorted_tables):
                conn.execute(table.delete())
        SessionLocal = sessionmaker(bind=engine, future=True)
        session = SessionLocal()
        try:
            yield session
        finally:
            session.close()
            engine.dispose()
        return

    # 回退：SQLite 内存库
    engine = create_engine("sqlite://", future=True)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, future=True)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture()
async def redis_client():
    if not TEST_REDIS_URL:
        pytest.skip("Redis 集成环境未提供（设置 TEST_REDIS_URL 后再跑）")
    import redis.asyncio as aioredis

    client = aioredis.from_url(TEST_REDIS_URL, decode_responses=True)
    try:
        yield client
    finally:
        keys = await client.keys("slm_mcp_flow:*")
        if keys:
            await client.delete(*keys)
        await client.aclose()
