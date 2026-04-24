"""
Adapters

Bridge layer between old and new architectures.
Allows gradual migration without breaking existing routes.
"""

from .test_executor_adapter import TestExecutorAdapter

__all__ = ["TestExecutorAdapter"]

