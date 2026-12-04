# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

import json
from typing import Any, Optional

from slm_mcp_flow.db.redis import PREFIX_SNAPSHOT, redis_client

TTL_SECONDS = 86400 * 7  # 7 天


async def save_snapshot(task_id: str, state: Any) -> None:
    key = f"{PREFIX_SNAPSHOT}{task_id}"
    data = json.dumps(state, ensure_ascii=False, default=str)
    await redis_client.set(key, data, ex=TTL_SECONDS)


async def load_snapshot(task_id: str) -> Optional[dict]:
    key = f"{PREFIX_SNAPSHOT}{task_id}"
    raw = await redis_client.get(key)
    if not raw:
        return None
    return json.loads(raw)


async def del_snapshot(task_id: str) -> None:
    key = f"{PREFIX_SNAPSHOT}{task_id}"
    await redis_client.delete(key)
