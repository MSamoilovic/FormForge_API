import io

from fastapi import APIRouter, Depends, status
from starlette.requests import Request
from starlette.responses import StreamingResponse

from app.api.deps import get_submission_commands, get_submission_queries
from app.api.submission_schema import SubmissionCreate, SubmissionResponse
from app.application.submissions.commands import (
    SubmissionCommandHandler,
    SubmitResponseCommand,
)
from app.application.submissions.queries import (
    ListSubmissionsQuery,
    SubmissionQueryHandler,
)
from app.core.security import require_scope
from app.domain.entities.user import User

router = APIRouter()


@router.post(
    "/{form_id}/submissions",
    response_model=SubmissionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_submission_for_form(
    form_id: int,
    submission: SubmissionCreate,
    commands: SubmissionCommandHandler = Depends(get_submission_commands),
):
    return await commands.submit(
        SubmitResponseCommand(form_id=form_id, data=submission.data)
    )


@router.get("/{form_id}", response_model=list[SubmissionResponse])
async def read_submissions_for_form(
    form_id: int,
    queries: SubmissionQueryHandler = Depends(get_submission_queries),
    current_user: User = Depends(require_scope("read")),
):
    return await queries.list(ListSubmissionsQuery(form_id=form_id), actor=current_user)


@router.get("/{form_id}/export", response_class=StreamingResponse)
async def export_form_submissions(
    form_id: int,
    request: Request,
    queries: SubmissionQueryHandler = Depends(get_submission_queries),
    current_user: User = Depends(require_scope("read")),
):
    # Every query param is passed on as a filter candidate; the handler keeps
    # only those that name a field of the form.
    query = ListSubmissionsQuery(form_id=form_id, filters=dict(request.query_params))
    csv_content = await queries.export_csv(query, actor=current_user)

    return StreamingResponse(
        io.StringIO(csv_content),
        media_type="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=form_{form_id}_submissions.csv"
        },
    )
