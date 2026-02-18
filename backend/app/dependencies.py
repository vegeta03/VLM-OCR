from fastapi import HTTPException, Request, status

from app.services.glmocr_service import GlmOcrService


def get_ocr_service(request: Request) -> GlmOcrService:
    service = getattr(request.app.state, "ocr_service", None)
    if not isinstance(service, GlmOcrService):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OCR service is not initialized.",
        )
    return service
