"""
Test Run Repository Interface

Defines the contract for persisting and retrieving TestRun aggregates.
"""
from abc import abstractmethod
from typing import List, Optional

from src.iqap.domain.shared.interfaces import IRepository
from ..entities import TestRun, TestRunId
from ..value_objects import TestStatus


class ITestRunRepository(IRepository[TestRun, TestRunId]):
    """
    Repository interface for TestRun aggregate.
    
    This interface defines domain-specific query methods beyond
    the base repository operations.
    """
    
    @abstractmethod
    async def find_by_status(
        self, 
        status: TestStatus,
        skip: int = 0,
        limit: int = 100
    ) -> List[TestRun]:
        """
        Find test runs by status.
        
        Args:
            status: Test status to filter by
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of test runs matching the status
        """
        pass
    
    @abstractmethod
    async def find_running_tests(self) -> List[TestRun]:
        """
        Find all currently running tests.
        
        Returns:
            List of running test runs
        """
        pass
    
    @abstractmethod
    async def find_by_target_url(
        self,
        target_url: str,
        skip: int = 0,
        limit: int = 100
    ) -> List[TestRun]:
        """
        Find test runs by target URL.
        
        Args:
            target_url: Target URL to filter by
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of test runs for the target URL
        """
        pass
    
    @abstractmethod
    async def get_with_steps(self, id: TestRunId) -> Optional[TestRun]:
        """
        Get test run with all its steps loaded.
        
        Args:
            id: Test run identifier
            
        Returns:
            TestRun with steps loaded, or None if not found
        """
        pass

