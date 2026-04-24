"""Domain Interfaces"""
from .entity import Entity
from .repository import IRepository
from .unit_of_work import IUnitOfWork

__all__ = ["Entity", "IRepository", "IUnitOfWork"]

