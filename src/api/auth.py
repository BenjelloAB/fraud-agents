"""Analyst authentication for write actions (header X-Analyst-API-Key vs env ANALYST_API_KEY)."""
from __future__ import annotations

import hmac
import os
from typing import Optional

from fastapi import Header, HTTPException


def require_analyst(x_analyst_api_key: Optional[str] = Header(default=None)) -> str:
    """401 if the header is missing, 403 if wrong. Fails closed when no key is configured."""
    if not x_analyst_api_key:
        raise HTTPException(401, "X-Analyst-API-Key header is required")
    expected = os.environ.get("ANALYST_API_KEY", "")
    if not expected:
        raise HTTPException(403, "analyst authentication is not configured (set ANALYST_API_KEY)")
    if not hmac.compare_digest(x_analyst_api_key.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(403, "invalid analyst API key")
    return "analyst"
