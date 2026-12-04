# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

"""集成测试共享夹具。

- ``db_session``：SQLite 内存库，建全量表结构，用于不依赖 PostgreSQL 方言的
  数据层隔离/落库用例；真实 PG 行为由 CI 内的 testcontainers/compose 夹具覆盖。
- ``redis_available``：探测 ``TEST_REDIS_URL``；未提供时跳过依赖 Redis 的用例
  （会话、快照、配额计数、限流窗口等）。
"""
import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from slm_mcp_flow.db.session import Base


@pytest.fixture()
def db_session():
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
def redis_available():
    if not os.getenv("TEST_REDIS_URL"):
        pytest.skip("Redis 集成环境未提供（设置 TEST_REDIS_URL 后再跑）")
    return os.getenv("TEST_REDIS_URL")
