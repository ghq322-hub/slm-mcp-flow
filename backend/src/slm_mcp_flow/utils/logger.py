# Copyright 2026 slm-mcp-flow contributors
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# See the LICENSE file in the project root for license information.

import logging

import structlog

from slm_mcp_flow.config import settings


def setup_logging() -> None:
    logging.basicConfig(level=getattr(logging, settings.LOG_LEVEL, logging.INFO))
    structlog.configure(
        processors=[
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.add_log_level,
            structlog.processors.JSONRenderer(),
        ]
    )


logger = structlog.get_logger("slm_mcp_flow")
