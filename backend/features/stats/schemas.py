"""Schemi Pydantic per la Dashboard."""
from __future__ import annotations

from pydantic import BaseModel, Field


class ManualUsageIn(BaseModel):
    model: str = ""
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    duration_ms: int = Field(default=0, ge=0)
    agent_id: str = ""
