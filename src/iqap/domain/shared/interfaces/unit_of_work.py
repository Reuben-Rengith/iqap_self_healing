"""
Unit of Work Interface

Coordinates multiple repository operations as a single transaction.
"""
from abc import ABC, abstractmethod
from typing import TypeVar, Generic


TRepository = TypeVar('TRepository')


class IUnitOfWork(ABC):
    """
    Unit of Work pattern interface.
    
    Manages transactional consistency across multiple repository operations.
    All changes are committed together or rolled back on error.
    
    Example:
        async with uow:
            test_run = await uow.test_runs.get_by_id(test_id)
            test_run.mark_completed()
            await uow.test_runs.update(test_run)
            await uow.commit()  # All changes committed together
    """
    
    @abstractmethod
    async def __aenter__(self):
        """Begin transaction."""
        pass
    
    @abstractmethod
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """End transaction (commit or rollback)."""
        pass
    
    @abstractmethod
    async def commit(self) -> None:
        """Commit all pending changes."""
        pass
    
    @abstractmethod
    async def rollback(self) -> None:
        """Rollback all pending changes."""
        pass

