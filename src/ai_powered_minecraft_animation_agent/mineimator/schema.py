from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Timeline(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    type: str
    temp: str | None = None
    parent: str
    part_of: str | None = None
    model_part_name: str | None = None
    keyframes: dict[int, dict[str, Any]] = Field(default_factory=dict)


class Project(BaseModel):
    model_config = ConfigDict(extra="allow")

    format: int
    created_in: str
    project: dict[str, Any] = Field(default_factory=dict)
    render: dict[str, Any] = Field(default_factory=dict)
    background: dict[str, Any] = Field(default_factory=dict)
    templates: list[dict[str, Any]] = Field(default_factory=list)
    timelines: list[Timeline] = Field(default_factory=list)
    resources: list[dict[str, Any]] = Field(default_factory=list)
