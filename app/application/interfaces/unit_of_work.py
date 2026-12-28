from abc import ABC, abstractmethod


class IUnitOfWork(ABC):
    """The transaction boundary of a command.

    Repositories only stage changes (and flush them, so generated ids and
    defaults are available); nothing is stored until the command handler
    calls `commit()`. A handler commits once, after its last write, so a
    command's writes are stored together or not at all: if anything raises
    before the commit, the request's session is closed and its pending
    changes are rolled back.
    """

    @abstractmethod
    async def commit(self) -> None:
        """Store every change staged since the last commit."""
