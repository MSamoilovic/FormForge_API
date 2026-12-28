"""SubmissionCommandHandler and SubmissionQueryHandler with in-memory repositories."""

import pytest

from app.application.errors import (
    BusinessRuleError,
    NotFoundError,
    PermissionDeniedError,
)
from app.application.submissions.commands import (
    SubmissionCommandHandler,
    SubmitResponseCommand,
)
from app.application.submissions.queries import (
    ListSubmissionsQuery,
    SubmissionQueryHandler,
)
from app.domain.entities.submission import Submission
from app.domain.entities.user import UserRole
from tests.unit.factories import build_form, build_user
from tests.unit.fakes import (
    InMemoryFormRepository,
    InMemorySubmissionRepository,
    InMemoryUnitOfWork,
)

OWNER = build_user(1)
STRANGER = build_user(2)
ADMIN = build_user(3, role=UserRole.SUPER_ADMIN)


@pytest.fixture
def forms() -> InMemoryFormRepository:
    # Form 1 has fields "q" and "n" (see build_form); form 2 belongs to no one.
    return InMemoryFormRepository(
        build_form(1, owner_id=OWNER.id), build_form(2, owner_id=None)
    )


@pytest.fixture
def submissions() -> InMemorySubmissionRepository:
    return InMemorySubmissionRepository(
        Submission(form_id=1, data={"q": "apple", "n": 1}),
        Submission(form_id=1, data={"q": "banana", "n": 2}),
        Submission(form_id=2, data={"q": "other form"}),
    )


@pytest.fixture
def queries(forms, submissions) -> SubmissionQueryHandler:
    return SubmissionQueryHandler(submissions, forms)


@pytest.fixture
def uow() -> InMemoryUnitOfWork:
    return InMemoryUnitOfWork()


# --- Submit ---


async def test_submit_stores_the_response(forms, uow):
    repo = InMemorySubmissionRepository()
    submission = await SubmissionCommandHandler(repo, forms, uow).submit(
        SubmitResponseCommand(form_id=1, data={"q": "hi"})
    )
    assert submission.form_id == 1
    assert submission.data == {"q": "hi"}
    assert repo.submissions == [submission]
    assert uow.commits == 1


async def test_submit_to_a_missing_form_stores_nothing(forms, uow):
    repo = InMemorySubmissionRepository()
    with pytest.raises(NotFoundError, match="Form not found"):
        await SubmissionCommandHandler(repo, forms, uow).submit(
            SubmitResponseCommand(form_id=9, data={})
        )
    assert repo.submissions == []
    assert uow.commits == 0


async def test_submit_that_does_not_fit_the_form_stores_nothing(forms, uow):
    repo = InMemorySubmissionRepository()
    with pytest.raises(BusinessRuleError, match="Unknown fields: 'zip'"):
        await SubmissionCommandHandler(repo, forms, uow).submit(
            SubmitResponseCommand(form_id=1, data={"q": "hi", "zip": "1"})
        )
    assert repo.submissions == []
    assert uow.commits == 0


# --- List ---


async def test_owner_lists_the_forms_submissions_newest_first(queries):
    result = await queries.list(ListSubmissionsQuery(form_id=1), actor=OWNER)
    assert [s.data["q"] for s in result] == ["banana", "apple"]


async def test_another_user_cannot_list(queries):
    with pytest.raises(PermissionDeniedError, match="this form's submissions"):
        await queries.list(ListSubmissionsQuery(form_id=1), actor=STRANGER)


async def test_ownerless_form_is_readable_only_by_super_admin(queries):
    with pytest.raises(PermissionDeniedError):
        await queries.list(ListSubmissionsQuery(form_id=2), actor=OWNER)
    result = await queries.list(ListSubmissionsQuery(form_id=2), actor=ADMIN)
    assert len(result) == 1


async def test_list_for_a_missing_form(queries):
    with pytest.raises(NotFoundError, match="Form not found"):
        await queries.list(ListSubmissionsQuery(form_id=9), actor=OWNER)


async def test_only_filters_naming_a_form_field_reach_the_repository(
    queries, submissions
):
    query = ListSubmissionsQuery(
        form_id=1, filters={"q": "ban", "not_a_field": "x", "n": ""}
    )
    result = await queries.list(query, actor=OWNER)

    assert submissions.last_filters == {"q": "ban", "n": ""}
    assert [s.data["q"] for s in result] == ["banana"]


# --- Export ---


async def test_export_renders_csv_with_the_form_columns(queries):
    csv_text = await queries.export_csv(ListSubmissionsQuery(form_id=1), actor=OWNER)
    lines = csv_text.splitlines()
    assert lines[0] == "id,submitted_at,q,n"
    assert len(lines) == 3


async def test_export_with_no_matches_raises(queries):
    query = ListSubmissionsQuery(form_id=1, filters={"q": "no-such-value"})
    with pytest.raises(NotFoundError, match="No submissions found"):
        await queries.export_csv(query, actor=OWNER)


async def test_export_checks_access_before_anything_else(queries, submissions):
    with pytest.raises(PermissionDeniedError):
        await queries.export_csv(ListSubmissionsQuery(form_id=1), actor=STRANGER)
    assert submissions.last_filters is None  # never queried
