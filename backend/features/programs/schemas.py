"""Schemi Pydantic per i Programmi."""
from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class ProgramIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    kind: str = Field(default="cli", pattern="^(cli|mcp|internal|webapp)$")
    command: str = ""
    args: List[str] = Field(default_factory=list)
    cwd: str = ""
    env: dict = Field(default_factory=dict)
    mcp_server_id: str = ""
    target_tab: str = ""
    target_url: str = ""
    enabled: bool = True
    requires_approval: bool = True
    timeout_sec: int = Field(default=30, ge=1, le=300)
    allowlist: List[str] = Field(default_factory=list)
    icon: str = ""


class ProgramPatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = None
    kind: Optional[str] = Field(default=None, pattern="^(cli|mcp|internal|webapp)$")
    command: Optional[str] = None
    args: Optional[List[str]] = None
    cwd: Optional[str] = None
    env: Optional[dict] = None
    mcp_server_id: Optional[str] = None
    target_tab: Optional[str] = None
    target_url: Optional[str] = None
    enabled: Optional[bool] = None
    requires_approval: Optional[bool] = None
    timeout_sec: Optional[int] = Field(default=None, ge=1, le=300)
    allowlist: Optional[List[str]] = None
    icon: Optional[str] = None


class RunRequest(BaseModel):
    approved: bool = False
