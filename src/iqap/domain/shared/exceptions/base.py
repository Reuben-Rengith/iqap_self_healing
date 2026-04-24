"""
Base Domain Exceptions

All domain exceptions inherit from these base classes.
This ensures consistent error handling across the application.
"""
from typing import Any, Dict, Optional


class DomainException(Exception):
    """
    Base exception for all domain-related errors.
    
    Domain exceptions represent business rule violations or
    invalid domain operations.
    """
    
    def __init__(
        self, 
        message: str, 
        code: str = "DOMAIN_ERROR",
        details: Optional[Dict[str, Any]] = None
    ):
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details or {}
    
    def __str__(self) -> str:
        return f"[{self.code}] {self.message}"
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "error": self.code,
            "message": self.message,
            "details": self.details
        }


class EntityNotFoundException(DomainException):
    """Raised when an entity cannot be found."""
    
    def __init__(self, entity_name: str, entity_id: Any):
        super().__init__(
            message=f"{entity_name} with ID {entity_id} not found",
            code="ENTITY_NOT_FOUND",
            details={"entity_name": entity_name, "entity_id": str(entity_id)}
        )


class InvalidDomainOperationException(DomainException):
    """Raised when a domain operation violates business rules."""
    
    def __init__(self, message: str, operation: str):
        super().__init__(
            message=message,
            code="INVALID_OPERATION",
            details={"operation": operation}
        )


class DomainValidationException(DomainException):
    """Raised when domain validation fails."""
    
    def __init__(self, message: str, field: str, value: Any):
        super().__init__(
            message=message,
            code="VALIDATION_ERROR",
            details={"field": field, "value": str(value)}
        )

