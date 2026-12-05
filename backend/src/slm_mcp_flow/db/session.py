# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

from slm_mcp_flow.config import settings

_kwargs = {"pool_pre_ping": True, "future": True}
# SQLite 内存/文件库不支持连接池参数
if not settings.DATABASE_URL.startswith("sqlite"):
    _kwargs.update(
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_recycle=settings.DB_POOL_RECYCLE,
    )

# 项目依赖为 psycopg2-binary；显式锁定 psycopg2 方言，避免新版
# SQLAlchemy 默认探测 psycopg3（psycopg 模块）而报 ModuleNotFoundError。
_database_url = settings.DATABASE_URL
if _database_url.startswith("postgresql://"):
    _database_url = "postgresql+psycopg2://" + _database_url[len("postgresql://"):]

engine = create_engine(_database_url, **_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


def normalized_url() -> str:
    """返回规范化后的 SQLAlchemy 连接串（已锁定 psycopg2 方言）。"""
    return _database_url


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
