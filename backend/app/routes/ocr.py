from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.dependencies import get_ocr_service
from app.schemas.ocr import HealthResponse, OcrResponse
from app.services.glmocr_service import (
    GlmOcrService,
    InvalidUploadError,
    OcrServiceError,
    OversizedUploadError,
    UnsupportedFileTypeError,
)

router = APIRouter(prefix="/api", tags=["ocr"])


@router.get("/health", response_model=HealthResponse)
async def health(service: GlmOcrService = Depends(get_ocr_service)) -> HealthResponse:
    reachable, detail = service.health_check()
    return HealthResponse(
        status="ok" if reachable else "degraded",
        model=service.ollama_model,
        ollama_reachable=reachable,
        detail=detail,
    )


@router.post("/ocr", response_model=OcrResponse)
async def parse_ocr(
    service: GlmOcrService = Depends(get_ocr_service),
    file: UploadFile = File(...),
) -> OcrResponse:
    try:
        file_bytes = await file.read()
        parsed = service.parse_upload(
            file_bytes=file_bytes,
            filename=file.filename or "upload.bin",
            content_type=file.content_type or "application/octet-stream",
        )
    except UnsupportedFileTypeError as err:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(err)) from err
    except OversizedUploadError as err:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(err)) from err
    except InvalidUploadError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err)) from err
    except OcrServiceError as err:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"OCR pipeline error: {err}",
        ) from err

    return OcrResponse(
        markdown=parsed.markdown,
        json_output=parsed.structured,
        latex=parsed.latex,
        image_links=parsed.image_links,
        filename=parsed.filename,
        duration_ms=parsed.duration_ms,
    )
