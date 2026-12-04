# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

from typing import Any, Dict, List, Optional

from langchain_openai import OpenAIEmbeddings
from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, PointStruct, VectorParams

from slm_mcp_flow.config import settings

COLLECTION = "slm_mcp_flow_long_memory"

_embedder: Optional[OpenAIEmbeddings] = None
_client: Optional[QdrantClient] = None


def _get_embedder() -> OpenAIEmbeddings:
    global _embedder
    if _embedder is None:
        _embedder = OpenAIEmbeddings(
            base_url=settings.OPENAI_BASE_URL,
            openai_api_key=settings.OPENAI_API_KEY,
            model=settings.EMBEDDING_MODEL,
            # 关闭 tiktoken 上下文长度预检分块，兼容 Ollama 等 OpenAI 兼容嵌入端点。
            check_embedding_ctx_length=False,
        )
    return _embedder


def _get_client() -> QdrantClient:
    global _client
    if _client is None:
        _client = QdrantClient(url=settings.QDRANT_URL)
    return _client


def ensure_collection() -> None:
    client = _get_client()
    try:
        client.get_collection(COLLECTION)
    except Exception:
        client.create_collection(
            collection_name=COLLECTION,
            vectors_config=VectorParams(size=settings.EMBEDDING_DIM, distance=Distance.COSINE),
        )


async def add_memory(text: str, meta: Optional[Dict[str, Any]] = None) -> None:
    if not text or not text.strip():
        return
    ensure_collection()
    embedder = _get_embedder()
    vector = await embedder.aembed_query(text)
    point = PointStruct(
        id=abs(hash(text + str(meta))),
        vector=vector,
        payload={"text": text, **(meta or {})},
    )
    _get_client().upsert(COLLECTION, points=[point])


async def search_memory(query: str, top_k: int = 3) -> List[Dict[str, Any]]:
    if not query or not query.strip():
        return []
    ensure_collection()
    embedder = _get_embedder()
    vector = await embedder.aembed_query(query)
    res = _get_client().query_points(collection_name=COLLECTION, query=vector, limit=top_k)
    return [hit.payload for hit in res.points if hit.payload]
