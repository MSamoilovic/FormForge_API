from functools import lru_cache

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.auth.commands import AuthCommandHandler
from app.application.auth.queries import AuthQueryHandler
from app.application.forms.commands import FormCommandHandler
from app.application.forms.excel_import import ExcelImportService
from app.application.forms.queries import FormQueryHandler
from app.application.interfaces.form_repository import IFormRepository
from app.application.interfaces.submission_repository import ISubmissionRepository
from app.application.interfaces.unit_of_work import IUnitOfWork
from app.application.interfaces.user_repository import IUserRepository
from app.application.services.ai_service import AIService
from app.application.submissions.commands import SubmissionCommandHandler
from app.application.submissions.queries import SubmissionQueryHandler
from app.application.users.commands import UserCommandHandler
from app.application.users.queries import UserQueryHandler
from app.infrastructure.database.session import get_db
from app.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from app.infrastructure.repositories.form_repository import FormRepository
from app.infrastructure.repositories.submission_repository import SubmissionRepository
from app.infrastructure.repositories.user_repository import UserRepository


def get_unit_of_work(db: AsyncSession = Depends(get_db)) -> IUnitOfWork:
    """Commits the same session the request's repositories use (FastAPI
    caches `get_db` per request)."""
    return SqlAlchemyUnitOfWork(db)


def get_form_repository(db: AsyncSession = Depends(get_db)) -> IFormRepository:
    return FormRepository(db)


def get_form_commands(
    repo: IFormRepository = Depends(get_form_repository),
    uow: IUnitOfWork = Depends(get_unit_of_work),
) -> FormCommandHandler:
    return FormCommandHandler(repo, uow)


def get_form_queries(
    repo: IFormRepository = Depends(get_form_repository),
) -> FormQueryHandler:
    return FormQueryHandler(repo)


def get_submission_repository(
    db: AsyncSession = Depends(get_db),
) -> ISubmissionRepository:
    return SubmissionRepository(db_session=db)


def get_submission_commands(
    submissions: ISubmissionRepository = Depends(get_submission_repository),
    forms: IFormRepository = Depends(get_form_repository),
    uow: IUnitOfWork = Depends(get_unit_of_work),
) -> SubmissionCommandHandler:
    return SubmissionCommandHandler(submissions, forms, uow)


def get_submission_queries(
    submissions: ISubmissionRepository = Depends(get_submission_repository),
    forms: IFormRepository = Depends(get_form_repository),
) -> SubmissionQueryHandler:
    return SubmissionQueryHandler(submissions, forms)


def get_user_repository(db: AsyncSession = Depends(get_db)) -> IUserRepository:
    return UserRepository(db)


def get_auth_commands(
    repo: IUserRepository = Depends(get_user_repository),
    uow: IUnitOfWork = Depends(get_unit_of_work),
) -> AuthCommandHandler:
    return AuthCommandHandler(repo, uow)


def get_auth_queries(
    repo: IUserRepository = Depends(get_user_repository),
) -> AuthQueryHandler:
    return AuthQueryHandler(repo)


def get_user_commands(
    repo: IUserRepository = Depends(get_user_repository),
    uow: IUnitOfWork = Depends(get_unit_of_work),
) -> UserCommandHandler:
    return UserCommandHandler(repo, uow)


def get_user_queries(
    repo: IUserRepository = Depends(get_user_repository),
) -> UserQueryHandler:
    return UserQueryHandler(repo)


@lru_cache
def get_ai_service() -> AIService:
    """AIService holds an HTTP client, so it is instantiated once and shared across requests."""
    return AIService()


@lru_cache
def get_excel_import_service() -> ExcelImportService:
    """ExcelImportService is stateless, so a single shared instance is enough."""
    return ExcelImportService()
