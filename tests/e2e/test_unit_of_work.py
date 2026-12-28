"""Repositories stage writes; only the unit of work commits them.

These tests use the SQL repositories directly against the test database,
because the property under test is about the transaction, not HTTP: a
command's writes are stored together on `commit()`, or not at all.
"""

from app.domain.entities.form import Form
from app.domain.entities.submission import Submission
from app.infrastructure.database.session import SessionLocal
from app.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from app.infrastructure.repositories.form_repository import FormRepository
from app.infrastructure.repositories.submission_repository import SubmissionRepository


def _form() -> Form:
    return Form(name="UoW", fields=[{"id": "q", "type": "text", "label": "Q"}])


async def _form_exists(form_id: int) -> bool:
    async with SessionLocal() as session:
        return await FormRepository(session).get_by_id(form_id) is not None


async def test_writes_without_a_commit_are_not_stored(database):
    async with SessionLocal() as session:
        form = await FormRepository(session).add(_form())
        submission = await SubmissionRepository(session).add(
            Submission(form_id=form.id, data={"q": "a"})
        )
        # Flushed: ids and server defaults are already there.
        assert form.id is not None
        assert submission.submitted_at is not None
        # A handler raising here never reaches commit(); closing the
        # session rolls both writes back.

    assert not await _form_exists(form.id)


async def test_commit_stores_all_writes_together(database):
    async with SessionLocal() as session:
        form = await FormRepository(session).add(_form())
        submission = await SubmissionRepository(session).add(
            Submission(form_id=form.id, data={"q": "a"})
        )
        await SqlAlchemyUnitOfWork(session).commit()

    assert await _form_exists(form.id)
    async with SessionLocal() as session:
        stored = await SubmissionRepository(session).get_all_by_form_id(form.id)
    assert [s.id for s in stored] == [submission.id]
