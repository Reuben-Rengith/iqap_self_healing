"""State management for self-healing agent."""

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from datetime import datetime, UTC


@dataclass
class ElementContext:
    """Context about an element for healing"""
    original_selector: str
    action_type: str
    page_url: str
    page_title: Optional[str] = None
    surrounding_html: Optional[str] = None
    element_text: Optional[str] = None
    element_type: Optional[str] = None
    attributes: Dict[str, Any] = field(default_factory=dict)
    position: Dict[str, Any] = field(default_factory=dict)


@dataclass
class HealingAttempt:
    """Record of a healing attempt"""
    selector: str
    strategy: str
    success: bool
    confidence_score: int
    error_message: Optional[str] = None
    execution_time_ms: int = 0
    element_attributes: Optional[Dict[str, Any]] = None
    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class SelfHealingState:
    """State for self-healing operations"""
    
    # Element Context
    element_context: Optional[ElementContext] = None
    
    # Healing Process
    healing_in_progress: bool = False
    healing_started_at: Optional[datetime] = None
    attempts: List[HealingAttempt] = field(default_factory=list)
    max_attempts: int = 5
    current_attempt: int = 0
    
    # Configuration
    strategies_enabled: Dict[str, bool] = field(default_factory=lambda: {
        "ai": True,
        "xpath": True,
        "css": True,
        "text": True,
        "aria": True,
        "attribute": True,
        "visual": False
    })
    min_confidence_score: int = 50
    auto_update: bool = False
    require_approval: bool = True
    
    # Results
    successful_selector: Optional[str] = None
    successful_strategy: Optional[str] = None
    confidence_score: int = 0
    healing_duration_ms: int = 0
    
    # AI Analysis
    ai_suggestions: List[Dict[str, Any]] = field(default_factory=list)
    page_analysis: Optional[Dict[str, Any]] = None
    
    # Learning
    learned_patterns: List[Dict[str, Any]] = field(default_factory=list)
    similar_past_healings: List[Dict[str, Any]] = field(default_factory=list)
    
    def start_healing(self) -> None:
        """Start healing process"""
        self.healing_in_progress = True
        self.healing_started_at = datetime.now(UTC)
        self.attempts = []
        self.current_attempt = 0
    
    def add_attempt(self, attempt: HealingAttempt) -> None:
        """Add healing attempt"""
        self.attempts.append(attempt)
        self.current_attempt += 1
        if attempt.success:
            self.successful_selector = attempt.selector
            self.successful_strategy = attempt.strategy
            self.confidence_score = attempt.confidence_score
    
    def complete_healing(self, success: bool) -> None:
        """Complete healing process"""
        self.healing_in_progress = False
        if self.healing_started_at:
            duration = (datetime.now(UTC) - self.healing_started_at).total_seconds() * 1000
            self.healing_duration_ms = int(duration)
    
    def can_attempt_more(self) -> bool:
        """Check if more attempts are allowed"""
        return self.current_attempt < self.max_attempts and not self.successful_selector
    
    def get_attempts_summary(self) -> Dict[str, Any]:
        """Get summary of attempts"""
        return {
            "total_attempts": len(self.attempts),
            "successful": any(a.success for a in self.attempts),
            "strategies_tried": list(set(a.strategy for a in self.attempts)),
            "best_confidence": max((a.confidence_score for a in self.attempts), default=0),
            "duration_ms": self.healing_duration_ms
        }

