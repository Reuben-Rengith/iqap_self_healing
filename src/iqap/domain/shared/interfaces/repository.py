"""
Repository Interface

Base repository interface following the Repository pattern.
All repository interfaces inherit from this.
"""
from abc import ABC, abstractmethod
from typing import Generic, TypeVar, Optional, List

from .entity import Entity
from ..value_objects import Identifier


TEntity = TypeVar('TEntity', bound=Entity)
TId = TypeVar('TId', bound=Identifier)


class IRepository(ABC, Generic[TEntity, TId]):
    """
    Base repository interface.
    
    Repositories provide collection-like interface for accessing
    domain entities while hiding the underlying persistence mechanism.
    
    Example:
        class ITestRunRepository(IRepository[TestRun, TestRunId]):
            @abstractmethod
            async def find_by_status(self, status: TestStatus) -> List[TestRun]:
                pass
    """
    
    @abstractmethod
    async def get_by_id(self, id: TId) -> Optional[TEntity]:
        """
        Retrieve entity by ID.
        
        Args:
            id: Entity identifier
            
        Returns:
            Entity if found, None otherwise
        """
        pass
    
    @abstractmethod
    async def get_all(self, skip: int = 0, limit: int = 100) -> List[TEntity]:
        """
        Retrieve all entities with pagination.
        
        Args:
            skip: Number of entities to skip
            limit: Maximum number of entities to return
            
        Returns:
            List of entities
        """
        pass
    
    @abstractmethod
    async def add(self, entity: TEntity) -> TEntity:
        """
        Add new entity to repository.
        
        Args:
            entity: Entity to add
            
        Returns:
            Added entity (may have updated ID)
        """
        pass
    
    @abstractmethod
    async def update(self, entity: TEntity) -> TEntity:
        """
        Update existing entity.
        
        Args:
            entity: Entity to update
            
        Returns:
            Updated entity
        """
        pass
    
    @abstractmethod
    async def delete(self, id: TId) -> bool:
        """
        Delete entity by ID.
        
        Args:
            id: Entity identifier
            
        Returns:
            True if deleted, False if not found
        """
        pass
    
    @abstractmethod
    async def exists(self, id: TId) -> bool:
        """
        Check if entity exists.
        
        Args:
            id: Entity identifier
            
        Returns:
            True if exists, False otherwise
        """
        pass

