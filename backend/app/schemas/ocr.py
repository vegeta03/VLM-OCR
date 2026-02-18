from typing import Any, Literal

from pydantic import BaseModel, Field


class OcrResponse(BaseModel):
    markdown: str = ""
    json_output: Any = Field(default_factory=dict, alias="json_output")
    latex: str = ""
    image_links: list[str] = Field(default_factory=list)
    filename: str
    duration_ms: float


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    model: str
    ollama_reachable: bool
    detail: str | None = None
