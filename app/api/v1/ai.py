from fastapi import APIRouter, Depends

from app.api.access import require_form_author
from app.api.ai_schema import PromptRequest
from app.api.deps import get_ai_service
from app.api.form_schema import FormSchemaCreate
from app.application.services.ai_service import AIService
from app.core.config import settings
from app.core.rate_limit import SlidingWindowLimiter, rate_limit_per_user
from app.domain.entities.user import User

router = APIRouter()

# One limiter shared by every AI route, so the budget is per user, not per route.
ai_limiter = SlidingWindowLimiter(
    limit=settings.AI_RATE_LIMIT_REQUESTS,
    window_seconds=settings.AI_RATE_LIMIT_WINDOW_SECONDS,
)
# AI routes generate form schemas, so they are for roles that author forms:
# a `viewer` gets a 403 before the request counts against its limit.
require_ai_access = rate_limit_per_user(ai_limiter, authenticate=require_form_author)


async def debug_ai_prompt(
    request: PromptRequest,
    ai_service: AIService = Depends(get_ai_service),
    _user: User = Depends(require_ai_access),
):
    """Free-form prompt to the model. Registered only when AI_TEST_PROMPT_ENABLED."""
    return {"response": await ai_service.generate_response(request.prompt)}


if settings.AI_TEST_PROMPT_ENABLED:
    router.post("/test-prompt")(debug_ai_prompt)


@router.post("/generate-form-from-text", response_model=FormSchemaCreate)
async def generate_form_from_text(
    request: PromptRequest,
    ai_service: AIService = Depends(get_ai_service),
    _user: User = Depends(require_ai_access),
):
    # The prompt, the parsing and the validation live in AIService; a failure
    # is an AIServiceError, which app/api/errors.py turns into a 502.
    return await ai_service.generate_form(request.prompt)
