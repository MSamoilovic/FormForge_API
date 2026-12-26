"""
API endpoints for importing forms from Excel files.
"""

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from app.api.access import require_form_author
from app.api.deps import get_excel_import_service
from app.api.form_schema import FormSchemaCreate
from app.application.forms.excel_import import ExcelImportService
from app.domain.entities.user import User

router = APIRouter(prefix="/forms/import", tags=["Form Import"])

# --- Response Schemas ---


class ImportSuccessResponse(BaseModel):
    """Response when the import succeeds."""

    success: bool = True
    message: str = "Excel parsed successfully"
    form: FormSchemaCreate


class ImportErrorResponse(BaseModel):
    """Response when the import has errors."""

    success: bool = False
    message: str = "Validation errors found"
    errors: list[str]


# --- Helpers ---


async def _read_xlsx_upload(file: UploadFile) -> bytes:
    """Validate the upload is an .xlsx file and return its bytes, or raise 400."""
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="No file provided"
        )

    if not file.filename.endswith(".xlsx"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file type. Only .xlsx files are supported.",
        )

    try:
        return await file.read()
    except OSError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Error reading file: {e!s}",
        ) from e


async def _parse_upload(file: UploadFile, service: ExcelImportService):
    """Shared parse flow: read, parse, and return the success or 400 error response."""
    content = await _read_xlsx_upload(file)
    # openpyxl is synchronous and CPU-bound: in the event loop it would stall
    # every other request while it parses.
    success, definition, errors = await run_in_threadpool(service.parse_excel, content)

    if not success:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=ImportErrorResponse(errors=errors).model_dump(),
        )

    return ImportSuccessResponse(
        message="Excel parsed successfully. Use this data to create the form.",
        form=FormSchemaCreate.model_validate(definition, from_attributes=True),
    )


# --- Endpoints ---


@router.get(
    "/template",
    summary="Download Excel template",
    description="Download empty Excel template for form import.",
    response_class=StreamingResponse,
)
async def download_template(
    service: ExcelImportService = Depends(get_excel_import_service),
):
    """
    Download an empty Excel template for form import.

    The template contains:
    - **Form** sheet: name, description
    - **Fields** sheet: id, label, type, placeholder, required, options, min, max
    - **Instructions** sheet: How to fill in the template

    Example data is included in the template.
    """
    excel_file = service.generate_template()

    return StreamingResponse(
        excel_file,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=formforge_template.xlsx"},
    )


@router.post(
    "/excel",
    summary="Import form from Excel",
    description="Upload Excel file and parse it into form schema.",
    responses={
        200: {
            "model": ImportSuccessResponse,
            "description": "Excel parsed successfully",
        },
        400: {"model": ImportErrorResponse, "description": "Validation errors"},
    },
)
async def import_from_excel(
    file: UploadFile = File(..., description="Excel file (.xlsx)"),
    current_user: User = Depends(require_form_author),
    service: ExcelImportService = Depends(get_excel_import_service),
):
    """
    Import a form from an Excel file.

    **Requires authentication** (JWT) and a role other than `viewer`.

    The Excel file must contain:
    - **Form** sheet with columns: name, description
    - **Fields** sheet with columns: id, label, type, placeholder, required, options, min, max

    Returns JSON that can be used directly to create the form.

    **Validations:**
    - Form name is required
    - Every field must have an id, label, and type
    - Field IDs must be unique
    - Select/radio types require options
    - Number types require min and max
    """
    return await _parse_upload(file, service)


@router.post(
    "/excel/preview",
    summary="Preview form from Excel (no auth)",
    description="Upload Excel file and preview the form schema without authentication.",
    responses={
        200: {
            "model": ImportSuccessResponse,
            "description": "Excel parsed successfully",
        },
        400: {"model": ImportErrorResponse, "description": "Validation errors"},
    },
)
async def preview_from_excel(
    file: UploadFile = File(..., description="Excel file (.xlsx)"),
    service: ExcelImportService = Depends(get_excel_import_service),
):
    """
    Preview a form from an Excel file (no authentication).

    Same as the /excel endpoint, but does not require login.
    Useful for trying it out before registering.
    """
    return await _parse_upload(file, service)
