from __future__ import annotations

import json
import re
import tempfile
import time
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml
from ollama import Client, ResponseError

from app.core.settings import Settings

ALLOWED_MIME_TYPES: set[str] = {
    "application/pdf",
}
ALLOWED_MIME_PREFIXES: tuple[str, ...] = ("image/",)

DEFAULT_PROMPT: str = (
    "Recognize the text in the image and output in Markdown format. "
    "Preserve the original layout, headings, paragraphs, tables, formulas, and code blocks. "
    "Do not fabricate content."
)

_LATEX_BLOCK_RE = re.compile(r"\$\$(.+?)\$\$", re.DOTALL)
_LATEX_INLINE_RE = re.compile(r"(?<!\$)\$(?!\$)(.+?)(?<!\$)\$(?!\$)")
_IMAGE_URL_RE = re.compile(r"https?://\S+\.(?:png|jpe?g|gif|webp|svg|bmp|tiff?)", re.IGNORECASE)

_FALLBACK_LAYOUT_MODEL_DIR = "PaddlePaddle/PP-DocLayoutV3_safetensors"
_FALLBACK_LAYOUT_LABEL_TASK_MAPPING: dict[str, list[str]] = {
    "text": [
        "abstract",
        "algorithm",
        "content",
        "doc_title",
        "figure_title",
        "paragraph_title",
        "reference_content",
        "text",
        "vertical_text",
        "vision_footnote",
        "seal",
        "formula_number",
    ],
    "table": ["table"],
    "formula": ["display_formula", "inline_formula"],
    "skip": ["chart", "image"],
    "abandon": [
        "header",
        "footer",
        "number",
        "footnote",
        "aside_text",
        "reference",
        "footer_image",
        "header_image",
    ],
}
_FALLBACK_LAYOUT_ID2LABEL: dict[int, str] = {
    0: "abstract",
    1: "algorithm",
    2: "aside_text",
    3: "chart",
    4: "content",
    5: "display_formula",
    6: "doc_title",
    7: "figure_title",
    8: "footer",
    9: "footer_image",
    10: "footnote",
    11: "formula_number",
    12: "header",
    13: "header_image",
    14: "image",
    15: "inline_formula",
    16: "number",
    17: "paragraph_title",
    18: "reference",
    19: "reference_content",
    20: "seal",
    21: "table",
    22: "text",
    23: "vertical_text",
    24: "vision_footnote",
}


class OcrServiceError(Exception):
    """Base OCR service exception."""


class UnsupportedFileTypeError(OcrServiceError):
    """Raised when uploaded file type is not supported."""


class InvalidUploadError(OcrServiceError):
    """Raised when uploaded file is invalid before OCR execution."""


class OversizedUploadError(OcrServiceError):
    """Raised when uploaded file exceeds configured maximum size."""


@dataclass(slots=True)
class OcrResultData:
    markdown: str
    structured: Any
    latex: str
    image_links: list[str]
    duration_ms: float
    filename: str


class GlmOcrService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._ollama_client = Client(host=settings.ollama_host)
        self._settings.resolved_temp_dir.mkdir(parents=True, exist_ok=True)

    @property
    def ollama_model(self) -> str:
        return self._settings.ollama_model

    def health_check(self) -> tuple[bool, str]:
        try:
            self._ollama_client.show(self._settings.ollama_model)
            return True, "Model is reachable via Ollama."
        except ResponseError as err:
            return False, f"Ollama response error: {err.error}"
        except Exception as err:  # pragma: no cover - runtime/network dependent
            return False, f"Ollama connection failed: {err}"

    def parse_upload(
        self,
        *,
        file_bytes: bytes,
        filename: str,
        content_type: str,
    ) -> OcrResultData:
        self._validate_upload(file_bytes=file_bytes, content_type=content_type)

        start = time.perf_counter()
        safe_filename = self._sanitize_filename(filename)

        with tempfile.TemporaryDirectory(
            dir=self._settings.resolved_temp_dir,
            prefix="glmocr-",
        ) as temp_dir_str:
            temp_dir = Path(temp_dir_str)
            file_path = temp_dir / safe_filename
            file_path.write_bytes(file_bytes)

            runtime_config_path = self._build_runtime_config(temp_dir=temp_dir)
            markdown, structured = self._run_glmocr_parse(
                input_path=file_path,
                config_path=runtime_config_path,
            )

        latex = self._extract_latex(markdown)
        image_links = self._extract_image_links(structured, markdown)
        duration_ms = (time.perf_counter() - start) * 1000.0

        return OcrResultData(
            markdown=markdown,
            structured=structured,
            latex=latex,
            image_links=image_links,
            duration_ms=duration_ms,
            filename=safe_filename,
        )

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def _validate_upload(self, *, file_bytes: bytes, content_type: str) -> None:
        if len(file_bytes) == 0:
            raise InvalidUploadError("Uploaded file is empty.")
        if len(file_bytes) > self._settings.max_upload_bytes:
            raise OversizedUploadError(
                f"Upload exceeds max size of {self._settings.max_upload_bytes} bytes."
            )

        if content_type in ALLOWED_MIME_TYPES:
            return
        if any(content_type.startswith(prefix) for prefix in ALLOWED_MIME_PREFIXES):
            return

        raise UnsupportedFileTypeError(
            "Unsupported file type. Please upload an image or PDF file."
        )

    def _sanitize_filename(self, filename: str) -> str:
        candidate = Path(filename).name.strip()
        if not candidate:
            return "upload.bin"
        return candidate

    # ------------------------------------------------------------------
    # Config
    # ------------------------------------------------------------------

    def _build_runtime_config(self, *, temp_dir: Path) -> Path:
        base_config = self._load_base_config()
        pipeline = base_config.setdefault("pipeline", {})
        if not isinstance(pipeline, dict):
            raise OcrServiceError("Invalid GLM-OCR config: `pipeline` must be a mapping.")

        pipeline.setdefault("maas", {})
        if isinstance(pipeline["maas"], dict):
            pipeline["maas"]["enabled"] = False

        ocr_api = pipeline.setdefault("ocr_api", {})
        if not isinstance(ocr_api, dict):
            raise OcrServiceError("Invalid GLM-OCR config: `pipeline.ocr_api` must be a mapping.")

        host, port = self._parse_ollama_host()
        ocr_api["api_host"] = host
        ocr_api["api_port"] = port
        ocr_api["api_path"] = "/api/generate"
        ocr_api["api_mode"] = "ollama_generate"
        ocr_api["model"] = self._settings.ollama_model

        pipeline["enable_layout"] = True
        pipeline["max_workers"] = self._coerce_positive_int(pipeline.get("max_workers"), fallback=16)
        pipeline["page_maxsize"] = self._coerce_positive_int(pipeline.get("page_maxsize"), fallback=100)
        pipeline["region_maxsize"] = self._coerce_positive_int(
            pipeline.get("region_maxsize"),
            fallback=800,
        )

        page_loader = pipeline.setdefault("page_loader", {})
        if isinstance(page_loader, dict):
            page_loader["default_prompt"] = DEFAULT_PROMPT

        self._ensure_layout_defaults(pipeline)

        runtime_path = temp_dir / "glmocr.runtime.yaml"
        runtime_path.write_text(
            yaml.safe_dump(base_config, sort_keys=False),
            encoding="utf-8",
        )
        return runtime_path

    def _ensure_layout_defaults(self, pipeline: dict[str, Any]) -> None:
        layout = pipeline.setdefault("layout", {})
        if not isinstance(layout, dict):
            raise OcrServiceError("Invalid GLM-OCR config: `pipeline.layout` must be a mapping.")

        defaults = self._load_sdk_layout_defaults()

        model_dir = layout.get("model_dir")
        if not isinstance(model_dir, str) or not model_dir.strip():
            layout["model_dir"] = defaults["model_dir"]

        id2label = layout.get("id2label")
        if not isinstance(id2label, dict) or len(id2label) == 0:
            layout["id2label"] = deepcopy(defaults["id2label"])

        label_task_mapping = layout.get("label_task_mapping")
        if not isinstance(label_task_mapping, dict) or len(label_task_mapping) == 0:
            layout["label_task_mapping"] = deepcopy(defaults["label_task_mapping"])

    def _load_sdk_layout_defaults(self) -> dict[str, Any]:
        fallback = {
            "model_dir": _FALLBACK_LAYOUT_MODEL_DIR,
            "id2label": deepcopy(_FALLBACK_LAYOUT_ID2LABEL),
            "label_task_mapping": deepcopy(_FALLBACK_LAYOUT_LABEL_TASK_MAPPING),
        }

        try:
            import glmocr  # noqa: PLC0415
        except Exception:
            return fallback

        sdk_config_path = Path(getattr(glmocr, "__file__", "")).with_name("config.yaml")
        if not sdk_config_path.exists():
            return fallback

        try:
            loaded = yaml.safe_load(sdk_config_path.read_text(encoding="utf-8"))
        except Exception:
            return fallback

        if not isinstance(loaded, dict):
            return fallback
        pipeline = loaded.get("pipeline")
        if not isinstance(pipeline, dict):
            return fallback
        layout = pipeline.get("layout")
        if not isinstance(layout, dict):
            return fallback

        model_dir = layout.get("model_dir")
        id2label = layout.get("id2label")
        label_task_mapping = layout.get("label_task_mapping")

        if isinstance(model_dir, str) and model_dir.strip():
            fallback["model_dir"] = model_dir
        if isinstance(id2label, dict) and len(id2label) > 0:
            fallback["id2label"] = deepcopy(id2label)
        if isinstance(label_task_mapping, dict) and len(label_task_mapping) > 0:
            fallback["label_task_mapping"] = deepcopy(label_task_mapping)

        return fallback

    def _coerce_positive_int(self, value: Any, *, fallback: int) -> int:
        if isinstance(value, int) and value > 0:
            return value
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.isdigit():
                parsed = int(stripped)
                if parsed > 0:
                    return parsed
        return fallback

    def _load_base_config(self) -> dict[str, Any]:
        config_path = self._settings.resolved_config_path
        if not config_path.exists():
            raise OcrServiceError(f"GLM-OCR config not found at {config_path}.")

        loaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        if loaded is None:
            return {}
        if not isinstance(loaded, dict):
            raise OcrServiceError("GLM-OCR config file must be a top-level mapping.")
        return loaded

    def _parse_ollama_host(self) -> tuple[str, int]:
        host_value = self._settings.ollama_host
        if "://" not in host_value:
            host_value = f"http://{host_value}"

        parsed = urlparse(host_value)
        if parsed.hostname is None:
            raise OcrServiceError(f"Invalid OLLAMA_HOST value: {self._settings.ollama_host}")
        return parsed.hostname, parsed.port or 11434

    # ------------------------------------------------------------------
    # GLM-OCR execution
    # ------------------------------------------------------------------

    def _run_glmocr_parse(self, *, input_path: Path, config_path: Path) -> tuple[str, Any]:
        try:
            from glmocr import GlmOcr
        except Exception as err:  # pragma: no cover - dependency import issue
            raise OcrServiceError(
                "GLM-OCR SDK is unavailable. Install backend dependencies with `uv sync`."
            ) from err

        try:
            with GlmOcr(config_path=str(config_path)) as parser:
                # Always pass a single string path so SDKs that return a single
                # PipelineResult for str input do not get forced into list mode.
                result = parser.parse(str(input_path))
        except AttributeError as err:
            if "id2label" in str(err):
                raise OcrServiceError(
                    "GLM-OCR layout config is missing required `pipeline.layout.id2label` data. "
                    "Ensure layout defaults are present in the runtime config."
                ) from err
            raise OcrServiceError(f"GLM-OCR runtime attribute error: {err}") from err
        except Exception as err:
            raise OcrServiceError(self._build_parse_failure_message(err)) from err

        result = self._normalize_parse_result(result)
        markdown = self._extract_markdown(result)
        structured = self._extract_structured(result)
        return markdown, structured

    def _normalize_parse_result(self, result: Any) -> Any:
        """Normalize parser output across SDK variants.

        Some GLM-OCR versions return a list for list input and a single object for
        str input. We handle both defensively.
        """
        if isinstance(result, list):
            if not result:
                raise OcrServiceError("GLM-OCR returned an empty result list.")
            first = result[0]
            if first is None:
                raise OcrServiceError("GLM-OCR returned an invalid empty result entry.")
            return first
        return result

    def _build_parse_failure_message(self, err: Exception) -> str:
        raw_message = str(err).strip() or err.__class__.__name__
        if self._looks_like_ollama_connection_issue(raw_message):
            return (
                f"GLM-OCR could not reach Ollama at {self._settings.ollama_host}. "
                "Start Ollama, ensure port 11434 is reachable from this environment, "
                f"and pull model `{self._settings.ollama_model}` with `make pull-model`. "
                f"Original error: {raw_message}"
            )
        return f"GLM-OCR parse failed: {raw_message}"

    def _looks_like_ollama_connection_issue(self, message: str) -> bool:
        normalized = message.lower()
        connection_markers = (
            "failed to connect to api server",
            "connection refused",
            "max retries exceeded",
            "name or service not known",
            "temporary failure in name resolution",
            "failed to establish a new connection",
            "connect timeout",
        )
        return any(marker in normalized for marker in connection_markers)

    # ------------------------------------------------------------------
    # Output extraction helpers
    # ------------------------------------------------------------------

    def _extract_markdown(self, result: Any) -> str:
        for attribute in ("markdown_result", "markdown", "md"):
            value = getattr(result, attribute, None)
            if isinstance(value, str):
                return value

        if isinstance(result, dict):
            for key in ("markdown_result", "markdown", "md"):
                value = result.get(key)
                if isinstance(value, str):
                    return value

        return ""

    def _extract_structured(self, result: Any) -> Any:
        for attribute in ("json_result", "json", "structured"):
            value = getattr(result, attribute, None)
            if value is not None:
                return self._normalize_structured(value)

        if isinstance(result, dict):
            for key in ("json_result", "json", "structured", "data"):
                if key in result:
                    return self._normalize_structured(result[key])

        return {}

    def _normalize_structured(self, value: Any) -> Any:
        if isinstance(value, str):
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return {"raw": value}
        return value

    def _extract_latex(self, markdown: str) -> str:
        """Extract all LaTeX expressions (block and inline) from markdown."""
        if not markdown:
            return ""

        fragments: list[str] = []

        for match in _LATEX_BLOCK_RE.finditer(markdown):
            fragments.append(match.group(1).strip())

        for match in _LATEX_INLINE_RE.finditer(markdown):
            content = match.group(1).strip()
            if content:
                fragments.append(content)

        return "\n\n".join(fragments)

    def _extract_image_links(self, structured: Any, markdown: str) -> list[str]:
        """Collect image URLs/paths from structured JSON and markdown."""
        links: list[str] = []
        seen: set[str] = set()

        def _add(url: str) -> None:
            stripped = url.strip()
            if stripped and stripped not in seen:
                seen.add(stripped)
                links.append(stripped)

        # Walk structured output for image-labeled regions or content with URLs.
        if isinstance(structured, list):
            for item in structured:
                if not isinstance(item, dict):
                    continue
                if isinstance(item, dict) and str(item.get("label", "")).lower() in ("image", "chart", "figure"):
                    content = item.get("content", "")
                    if isinstance(content, str) and content.strip():
                        _add(content)
        elif isinstance(structured, dict):
            for item in structured.get("data", structured.get("regions", [])):
                if not isinstance(item, dict):
                    continue
                if str(item.get("label", "")).lower() in ("image", "chart", "figure"):
                    content = item.get("content", "")
                    if isinstance(content, str) and content.strip():
                        _add(content)

        # Extract image URLs from markdown text.
        for match in _IMAGE_URL_RE.finditer(markdown):
            _add(match.group(0))

        # Markdown image syntax: ![alt](url)
        for match in re.finditer(r"!\[[^\]]*\]\(([^)]+)\)", markdown):
            _add(match.group(1))

        return links
