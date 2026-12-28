"""
In-memory repositories and unit of work for unit tests.

They implement the application's repository interfaces, so the abstract base
classes fail the test immediately if an interface gains a method the fake
doesn't have. Entities are plain SQLAlchemy objects that are never attached
to a session.
"""

from collections.abc import Mapping, Sequence
from datetime import timedelta
from itertools import count

from app.application.interfaces.form_repository import IFormRepository
from app.application.interfaces.submission_repository import ISubmissionRepository
from app.application.interfaces.unit_of_work import IUnitOfWork
from app.application.interfaces.user_repository import IUserRepository
from app.core.time import utcnow
from app.domain.entities.api_key import APIKey
from app.domain.entities.form import Form
from app.domain.entities.submission import Submission
from app.domain.entities.user import User


class InMemoryUnitOfWork(IUnitOfWork):
    """Counts commits: a command handler must commit exactly once, after its
    last write, and not at all when it raises before writing."""

    def __init__(self) -> None:
        self.commits = 0

    async def commit(self) -> None:
        self.commits += 1


class InMemoryFormRepository(IFormRepository):
    def __init__(self, *forms: Form):
        self.forms: dict[int, Form] = {}
        self._ids = count(1)
        self.saved = 0
        for form in forms:
            self._store(form)

    def _store(self, form: Form) -> Form:
        if form.id is None:
            form.id = next(self._ids)
        self.forms[form.id] = form
        return form

    async def get_by_id(self, form_id: int) -> Form | None:
        return self.forms.get(form_id)

    async def get_by_owner(self, owner_id: int) -> Sequence[Form]:
        return [f for f in self.forms.values() if f.owner_id == owner_id]

    async def add(self, form: Form) -> Form:
        return self._store(form)

    async def save(self, form: Form) -> Form:
        self.saved += 1
        return form

    async def delete(self, form: Form) -> None:
        del self.forms[form.id]


class InMemorySubmissionRepository(ISubmissionRepository):
    def __init__(self, *submissions: Submission):
        self.submissions: list[Submission] = []
        self._ids = count(1)
        # The filters the last get_all_by_form_id call received.
        self.last_filters: Mapping[str, str] | None = None
        for submission in submissions:
            self._store(submission)

    def _store(self, submission: Submission) -> Submission:
        submission.id = next(self._ids)
        if submission.submitted_at is None:
            # Newer ids are newer submissions, as in the database.
            submission.submitted_at = utcnow() + timedelta(seconds=submission.id)
        self.submissions.append(submission)
        return submission

    async def add(self, submission: Submission) -> Submission:
        return self._store(submission)

    async def get_all_by_form_id(
        self, form_id: int, filters: Mapping[str, str] | None = None
    ) -> Sequence[Submission]:
        self.last_filters = filters
        result = [s for s in self.submissions if s.form_id == form_id]
        for key, value in (filters or {}).items():
            if value:  # same rule as the SQL repository: empty values are skipped
                needle = str(value).lower()
                result = [
                    s for s in result if needle in str(s.data.get(key, "")).lower()
                ]
        return sorted(result, key=lambda s: s.submitted_at, reverse=True)


class InMemoryUserRepository(IUserRepository):
    def __init__(self, *users: User):
        self.users: dict[int, User] = {}
        self.api_keys: dict[int, APIKey] = {}
        self._user_ids = count(1)
        self._key_ids = count(1)
        self.saved_users = 0
        self.saved_keys = 0
        for user in users:
            self._store_user(user)

    def _store_user(self, user: User) -> User:
        if user.id is None:
            user.id = next(self._user_ids)
        self.users[user.id] = user
        return user

    def add_key(self, api_key: APIKey) -> APIKey:
        """Seed an existing key (test setup, not part of the interface)."""
        if api_key.id is None:
            api_key.id = next(self._key_ids)
        self.api_keys[api_key.id] = api_key
        return api_key

    async def get_by_id(self, user_id: int) -> User | None:
        return self.users.get(user_id)

    async def get_all(self) -> Sequence[User]:
        return sorted(self.users.values(), key=lambda u: u.id)

    async def get_by_email(self, email: str) -> User | None:
        return next((u for u in self.users.values() if u.email == email), None)

    async def get_by_username(self, username: str) -> User | None:
        return next((u for u in self.users.values() if u.username == username), None)

    async def get_by_login(self, login: str) -> User | None:
        # Same rule as the SQL repository: exact email, or lowercased username.
        return next(
            (
                u
                for u in self.users.values()
                if u.email == login or u.username == login.lower()
            ),
            None,
        )

    async def add(self, user: User) -> User:
        return self._store_user(user)

    async def save(self, user: User) -> User:
        self.saved_users += 1
        return user

    async def get_api_key_by_id(self, key_id: int) -> APIKey | None:
        return self.api_keys.get(key_id)

    async def get_api_keys_by_user_id(self, user_id: int) -> Sequence[APIKey]:
        return [k for k in self.api_keys.values() if k.user_id == user_id]

    async def add_api_key(self, api_key: APIKey) -> APIKey:
        return self.add_key(api_key)

    async def save_api_key(self, api_key: APIKey) -> None:
        self.saved_keys += 1
