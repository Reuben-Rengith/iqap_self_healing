from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, ForeignKey, JSON, LargeBinary
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base

class TestRun(Base):
    __tablename__ = "test_runs"
    
    id = Column(Integer, primary_key=True, index=True)
    target_url = Column(String, nullable=False)
    natural_language_prompt = Column(Text, nullable=False)
    structured_steps = Column(JSON)  # Store the AI-generated test steps
    status = Column(String, default="pending")  # pending, running, completed, failed
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))
    error_message = Column(Text)

    # Automation framework settings
    automation_framework = Column(String, default="playwright", nullable=True)  # "playwright" | "selenium"
    browser_type = Column(String, default="chromium", nullable=True)  # "chromium" | "chrome" | "firefox" | "edge" | "safari"
    test_source = Column(String, default="ai_generated", nullable=True)  # "ai_generated" | "manual_upload"
    uploaded_test_file_id = Column(Integer, ForeignKey("selenium_test_cases.id"), nullable=True)  # Link to uploaded test

    # Visual regression settings
    enable_visual_regression = Column(Boolean, default=True)  # Enable by default to encourage usage
    visual_regression_config_id = Column(Integer, ForeignKey("visual_regression_configs.id"), nullable=True)
    auto_create_baselines = Column(Boolean, default=True)  # Auto-create baselines by default
    baseline_name_prefix = Column(String, nullable=True)
    
    # API testing settings
    enable_api_testing = Column(Boolean, default=False)  # Disabled by default to avoid overhead
    
    # Self-healing settings
    enable_self_healing = Column(Boolean, default=True)  # Enabled by default for better test resilience
    self_healing_config_id = Column(Integer, ForeignKey("self_healing_configs.id"), nullable=True)
    
    # Execution behavior settings
    # None = inherit from test suite or global config, True = stop on failure, False = continue
    stop_on_failure = Column(Boolean, nullable=True, default=None)  # None means inherit
    
    # Relationships
    steps = relationship("TestStep", back_populates="test_run", cascade="all, delete-orphan")
    screenshots = relationship("Screenshot", back_populates="test_run", cascade="all, delete-orphan")
    execution_logs = relationship("ExecutionLog", back_populates="test_run", cascade="all, delete-orphan")
    visual_regressions = relationship("VisualRegression", back_populates="test_run", cascade="all, delete-orphan")
    root_cause_analyses = relationship("RootCauseAnalysis", back_populates="test_run", cascade="all, delete-orphan")
    self_healing_events = relationship("SelfHealingEvent", back_populates="test_run", cascade="all, delete-orphan")
    test_suites = relationship("TestSuite", secondary="suite_test_runs", back_populates="test_runs")
    visual_regression_config = relationship("VisualRegressionConfig", foreign_keys=[visual_regression_config_id])
    self_healing_config = relationship("SelfHealingConfig", foreign_keys=[self_healing_config_id])

class TestStep(Base):
    __tablename__ = "test_steps"
    
    id = Column(Integer, primary_key=True, index=True)
    test_run_id = Column(Integer, ForeignKey("test_runs.id"), nullable=False)
    step_number = Column(Integer, nullable=False)
    action = Column(String, nullable=False)  # goto, click, type, etc.
    description = Column(Text)  # Natural language description
    selector = Column(String)  # CSS selector or element identifier
    value = Column(Text)  # Value for type actions
    url = Column(String)  # URL for goto/navigation actions
    timeout = Column(Integer)  # Timeout in milliseconds for wait actions
    expected_result = Column(Text)  # What we expect to happen
    actual_result = Column(Text)  # What actually happened
    status = Column(String, default="pending")  # pending, running, passed, failed, skipped
    error_message = Column(Text)
    execution_time_ms = Column(Integer)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    executed_at = Column(DateTime(timezone=True))
    # Test case grouping fields
    test_case_group = Column(String)  # Test case group name (e.g., "Valid Login Test")
    test_case_type = Column(String)  # Test case type (positive, negative, boundary)
    # Selenium-specific fields
    selenium_code = Column(Text)  # Generated Selenium Python code
    language = Column(String)  # Programming language (python, java, etc.)
    framework = Column(String)  # Testing framework (unittest, pytest, etc.)
    browser_type = Column(String)  # Browser type (chrome, firefox, edge)
    # Extra parameters for special actions (gojs_drag, etc.) stored as JSON string
    extra_params = Column(Text)  # JSON string for extra action parameters

    # Relationships
    test_run = relationship("TestRun", back_populates="steps")
    screenshots = relationship("Screenshot", back_populates="test_step")

class Screenshot(Base):
    __tablename__ = "screenshots"
    
    id = Column(Integer, primary_key=True, index=True)
    test_run_id = Column(Integer, ForeignKey("test_runs.id"), nullable=False)
    test_step_id = Column(Integer, ForeignKey("test_steps.id"), nullable=True)
    filename = Column(String)  # File path for stored screenshot
    base64_data = Column(LargeBinary)  # Alternative: store as base64
    capture_type = Column(String, default="step")  # step, error, final
    width = Column(Integer)
    height = Column(Integer)
    current_url = Column(String)  # URL where screenshot was captured
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    test_run = relationship("TestRun", back_populates="screenshots")
    test_step = relationship("TestStep", back_populates="screenshots")

class TestSuite(Base):
    __tablename__ = "test_suites"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)  # Suite name
    description = Column(Text)  # Suite description  
    suite_type = Column(String, default="feature")  # regression, feature, smoke, integration
    category = Column(String, default="general")  # Category for organization
    tags = Column(JSON)  # Array of tags for filtering
    target_url_pattern = Column(String)  # URL pattern or specific URL
    natural_language_prompt = Column(Text, nullable=False)  # The reusable prompt
    structured_steps = Column(JSON)  # Pre-generated steps (optional)
    is_public = Column(Boolean, default=False)  # Public suites vs private
    created_by = Column(String)  # User identifier (future feature)
    usage_count = Column(Integer, default=0)  # Track how often used
    last_used_at = Column(DateTime(timezone=True))  # Last usage timestamp
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # Prerequisite modules - Run these BEFORE the suite's own steps
    # Stored as JSON array of module IDs for simpler querying
    prerequisite_module_ids = Column(JSON)  # Array of module IDs to run first
    
    # Execution behavior settings
    # None = inherit from global config, True = stop on failure, False = continue on failure
    stop_on_failure = Column(Boolean, nullable=True, default=None)  # None means inherit from global
    
    # Relationships
    test_runs = relationship("TestRun", secondary="suite_test_runs", back_populates="test_suites")
    # Groups this suite belongs to (defined after TestSuiteGroup)
    groups = relationship("TestSuiteGroup", secondary="group_suite_membership", back_populates="suites")

# Association table for many-to-many relationship between test suites and test runs
from sqlalchemy import Table
suite_test_runs = Table(
    'suite_test_runs',
    Base.metadata,
    Column('suite_id', Integer, ForeignKey('test_suites.id'), primary_key=True),
    Column('test_run_id', Integer, ForeignKey('test_runs.id'), primary_key=True)
)

class VisualBaseline(Base):
    __tablename__ = "visual_baselines"
    
    id = Column(Integer, primary_key=True, index=True)
    test_suite_id = Column(Integer, ForeignKey("test_suites.id"), nullable=True)  # Optional: link to test suite
    baseline_name = Column(String, nullable=False)  # e.g., "login_page_baseline", "homepage_header"
    url_pattern = Column(String, nullable=False)  # URL or URL pattern this baseline applies to
    target_domain = Column(String, nullable=False)  # Domain/host of the target application (e.g., "example.com", "localhost:3000")
    viewport_width = Column(Integer, default=1280)
    viewport_height = Column(Integer, default=720)
    selector = Column(String, nullable=True)  # Optional: specific element selector to capture
    action = Column(String, nullable=True)  # Action that created this state (fill, click, goto, etc.)
    full_page = Column(Boolean, default=True)  # True for full page, False for element-specific
    baseline_screenshot = Column(LargeBinary, nullable=False)  # The baseline image
    screenshot_hash = Column(String, nullable=False)  # Hash for quick comparison
    element_selectors = Column(JSON)  # Array of critical elements to monitor
    ignore_regions = Column(JSON)  # Array of regions to ignore (dynamic content areas)
    baseline_metadata = Column(JSON)  # Additional metadata (browser info, timestamp, etc.)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    created_by = Column(String)  # User who created the baseline
    updated_by = Column(String)  # User who last updated the baseline
    is_active = Column(Boolean, default=True)
    
    # Versioning support
    version = Column(Integer, default=1)  # Version number for baseline updates
    previous_version_screenshot = Column(LargeBinary, nullable=True)  # Previous version backup
    
    # Relationships
    test_suite = relationship("TestSuite", backref="visual_baselines")
    visual_regressions = relationship("VisualRegression", back_populates="baseline", cascade="all, delete-orphan")

class VisualRegression(Base):
    __tablename__ = "visual_regressions"
    
    id = Column(Integer, primary_key=True, index=True)
    test_run_id = Column(Integer, ForeignKey("test_runs.id"), nullable=False)
    test_step_id = Column(Integer, ForeignKey("test_steps.id"), nullable=True)  # Which step detected the issue
    baseline_id = Column(Integer, ForeignKey("visual_baselines.id"), nullable=False)
    current_screenshot = Column(LargeBinary, nullable=False)  # The current screenshot being compared
    difference_screenshot = Column(LargeBinary, nullable=True)  # Visual diff highlighting differences
    similarity_score = Column(Integer, nullable=False)  # 0-100, higher = more similar
    difference_percentage = Column(Integer, nullable=False)  # 0-100, percentage of pixels different
    status = Column(String, default="detected")  # detected, reviewed, approved, rejected
    severity = Column(String, default="medium")  # low, medium, high, critical
    
    # Detailed analysis results
    differences_found = Column(JSON)  # Array of detected differences with coordinates
    anomalies_detected = Column(JSON)  # Array of UI anomalies found
    elements_affected = Column(JSON)  # Array of elements that changed
    
    # AI Analysis results
    ai_analysis = Column(JSON)  # Detailed AI analysis results
    confidence_score = Column(Integer, default=0)  # AI confidence in the analysis (0-100)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    reviewed_at = Column(DateTime(timezone=True))
    reviewed_by = Column(String)  # User who reviewed the regression
    review_notes = Column(Text)
    
    # Relationships
    test_run = relationship("TestRun", back_populates="visual_regressions")
    test_step = relationship("TestStep", backref="visual_regressions")
    baseline = relationship("VisualBaseline", back_populates="visual_regressions")
    anomalies = relationship("VisualAnomaly", back_populates="visual_regression", cascade="all, delete-orphan")

class VisualAnomaly(Base):
    __tablename__ = "visual_anomalies"
    
    id = Column(Integer, primary_key=True, index=True)
    visual_regression_id = Column(Integer, ForeignKey("visual_regressions.id"), nullable=False)
    anomaly_type = Column(String, nullable=False)  # layout_shift, overlapping_elements, incorrect_font, color_change, missing_element, extra_element
    severity = Column(String, default="medium")  # low, medium, high, critical
    confidence = Column(Integer, default=0)  # AI confidence in detection (0-100)
    
    # Location and details
    bounding_box = Column(JSON)  # {x, y, width, height} of affected area
    element_selector = Column(String, nullable=True)  # CSS selector if element-specific
    affected_elements = Column(JSON)  # Array of affected elements
    
    # Specific anomaly details
    description = Column(Text, nullable=False)  # Human-readable description
    expected_value = Column(Text, nullable=True)  # What was expected
    actual_value = Column(Text, nullable=True)  # What was found
    
    # Visual evidence
    cropped_screenshot = Column(LargeBinary, nullable=True)  # Cropped image of the anomalous area
    annotated_screenshot = Column(LargeBinary, nullable=True)  # Screenshot with annotations/highlights
    
    # Additional context
    context = Column(JSON)  # Additional context data
    suggested_fix = Column(Text, nullable=True)  # AI-suggested fix
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    resolved_at = Column(DateTime(timezone=True))
    resolution_notes = Column(Text)
    
    # Relationships
    visual_regression = relationship("VisualRegression", back_populates="anomalies")

class VisualRegressionConfig(Base):
    __tablename__ = "visual_regression_configs"
    
    id = Column(Integer, primary_key=True, index=True)
    test_suite_id = Column(Integer, ForeignKey("test_suites.id"), nullable=True)
    config_name = Column(String, nullable=False)
    
    # Comparison settings
    # Default: 98% similarity, 2% difference tolerance
    # These are reasonable defaults that will catch real regressions while allowing
    # for minor rendering variations (font anti-aliasing, compression artifacts)
    similarity_threshold = Column(Integer, default=98)  # Minimum similarity score to pass (0-100)
    difference_threshold = Column(Integer, default=2)   # Maximum difference percentage to pass (0-100)
    
    # Detection settings
    detect_layout_shifts = Column(Boolean, default=True)
    detect_overlapping_elements = Column(Boolean, default=True)
    detect_color_changes = Column(Boolean, default=True)
    detect_font_changes = Column(Boolean, default=True)
    detect_missing_elements = Column(Boolean, default=True)
    detect_extra_elements = Column(Boolean, default=True)
    
    # AI settings
    ai_analysis_enabled = Column(Boolean, default=True)
    ai_confidence_threshold = Column(Integer, default=70)  # Minimum AI confidence to report (0-100)
    
    # Ignore settings
    ignore_dynamic_content = Column(Boolean, default=True)
    ignore_timestamps = Column(Boolean, default=True)
    ignore_ads = Column(Boolean, default=True)
    custom_ignore_selectors = Column(JSON)  # Array of CSS selectors to ignore
    
    # Notification settings
    alert_on_critical = Column(Boolean, default=True)
    alert_on_high = Column(Boolean, default=False)
    alert_email = Column(String, nullable=True)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    is_default = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    
    # Relationships
    test_suite = relationship("TestSuite", backref="visual_configs")


class SeleniumTestCase(Base):
    """Model for manually uploaded Selenium test cases"""

    __tablename__ = "selenium_test_cases"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    description = Column(Text)
    file_path = Column(String, nullable=False)  # Path to uploaded .py file
    file_content = Column(Text, nullable=False)  # Raw file content
    language = Column(String, default="python")  # "python" | "java" | "csharp" | "javascript"
    framework = Column(String, default="unittest")  # "unittest" | "pytest" | "testng" | "nunit"
    browser_requirements = Column(JSON)  # ["chrome", "firefox"] etc.
    dependencies = Column(JSON)  # Required packages/libraries
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    created_by = Column(String)
    is_active = Column(Boolean, default=True)

    # Relationships
    test_runs = relationship("TestRun", foreign_keys="TestRun.uploaded_test_file_id", backref="selenium_test_case")

class ExecutionLog(Base):
    """Persistent storage for test execution logs"""
    
    __tablename__ = "execution_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    test_run_id = Column(Integer, ForeignKey("test_runs.id"), nullable=False)
    test_step_id = Column(Integer, ForeignKey("test_steps.id"), nullable=True)
    log_level = Column(String, nullable=False)  # info, warning, error, debug
    message = Column(Text, nullable=False)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())
    
    # Additional context
    context_data = Column(JSON, nullable=True)  # Additional structured data
    
    # Relationships
    test_run = relationship("TestRun", back_populates="execution_logs")
    test_step = relationship("TestStep", backref="execution_logs")

class RootCauseAnalysis(Base):
    """AI-Driven Root Cause Analysis for test failures"""
    
    __tablename__ = "root_cause_analyses"
    
    id = Column(Integer, primary_key=True, index=True)
    test_run_id = Column(Integer, ForeignKey("test_runs.id"), nullable=False)
    test_step_id = Column(Integer, ForeignKey("test_steps.id"), nullable=True)  # Specific step that failed
    
    # Analysis Status
    status = Column(String, default="pending")  # pending, analyzing, completed, failed
    analysis_started_at = Column(DateTime(timezone=True))
    analysis_completed_at = Column(DateTime(timezone=True))
    
    # Root Cause Summary
    root_cause_summary = Column(Text)  # 1-2 sentence explanation
    error_classification = Column(String)  # UI, Network, Logic, Data, Timeout, etc.
    confidence_score = Column(Integer, default=0)  # 0-100, AI confidence in analysis
    
    # Detailed Analysis
    likely_causes = Column(JSON)  # Array of potential causes with confidence scores
    suggested_fixes = Column(JSON)  # Array of specific, actionable solutions
    prevention_tips = Column(JSON)  # Array of prevention strategies
    related_documentation = Column(JSON)  # Array of relevant documentation links
    
    # AI Analysis Metadata
    ai_model_used = Column(String)  # Which AI model was used for analysis
    analysis_duration_ms = Column(Integer)  # How long the analysis took
    evidence_processed = Column(JSON)  # List of evidence types that were analyzed
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # Relationships
    test_run = relationship("TestRun", back_populates="root_cause_analyses")
    test_step = relationship("TestStep", backref="root_cause_analyses")
    evidence_items = relationship("RCAEvidence", back_populates="rca", cascade="all, delete-orphan")
    insights = relationship("RCAInsight", back_populates="rca", cascade="all, delete-orphan")

class RCAEvidence(Base):
    """Evidence collected for Root Cause Analysis"""
    
    __tablename__ = "rca_evidence"
    
    id = Column(Integer, primary_key=True, index=True)
    rca_id = Column(Integer, ForeignKey("root_cause_analyses.id"), nullable=False)
    
    # Evidence Type and Content
    evidence_type = Column(String, nullable=False)  # screenshot, video, console_log, network_traffic, page_source, browser_state
    file_path = Column(String)  # Path to stored file (for screenshots, videos, HAR files)
    content = Column(Text)  # Direct content (for logs, page source, etc.)
    evidence_metadata = Column(JSON)  # Additional metadata (timestamp, size, format, etc.)
    
    # Collection Info
    collected_at = Column(DateTime(timezone=True), server_default=func.now())
    collection_method = Column(String)  # automatic, manual, triggered
    file_size_bytes = Column(Integer)
    mime_type = Column(String)
    
    # Analysis Status
    analyzed = Column(Boolean, default=False)
    analysis_results = Column(JSON)  # Results from analyzing this specific evidence
    
    # Relationships
    rca = relationship("RootCauseAnalysis", back_populates="evidence_items")

class RCAInsight(Base):
    """Individual insights generated during Root Cause Analysis"""
    
    __tablename__ = "rca_insights"
    
    id = Column(Integer, primary_key=True, index=True)
    rca_id = Column(Integer, ForeignKey("root_cause_analyses.id"), nullable=False)
    
    # Insight Details
    insight_type = Column(String, nullable=False)  # error_pattern, performance_issue, ui_anomaly, network_failure, etc.
    title = Column(String, nullable=False)  # Brief title of the insight
    description = Column(Text, nullable=False)  # Detailed description
    severity = Column(String, default="medium")  # low, medium, high, critical
    confidence = Column(Integer, default=0)  # 0-100, confidence in this insight
    
    # Evidence References
    evidence_ids = Column(JSON)  # Array of evidence IDs that support this insight
    source_location = Column(JSON)  # Where in the evidence this insight was found
    
    # Actionable Information
    suggested_action = Column(Text)  # What the developer should do
    code_snippet = Column(Text)  # Relevant code snippet if applicable
    documentation_links = Column(JSON)  # Relevant documentation
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    rca = relationship("RootCauseAnalysis", back_populates="insights")

class ApiSession(Base):
    """API Testing Session - collection of API requests captured or imported"""
    
    __tablename__ = "api_sessions"
    
    id = Column(Integer, primary_key=True, index=True)
    test_run_id = Column(Integer, ForeignKey("test_runs.id"), nullable=True)  # Link to test run if captured
    session_name = Column(String, nullable=False)  # Session name or collection name
    source_type = Column(String, default="captured")  # captured, imported, manual
    
    # Environment context captured during test
    environment_data = Column(JSON)  # Cookies, localStorage, sessionStorage, auth headers
    base_url = Column(String, nullable=True)  # Base URL for the session
    
    # Collection metadata
    description = Column(Text)
    total_requests = Column(Integer, default=0)
    successful_requests = Column(Integer, default=0)
    failed_requests = Column(Integer, default=0)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    created_by = Column(String)
    
    # Relationships
    test_run = relationship("TestRun", backref="api_sessions")
    api_requests = relationship("ApiRequest", back_populates="session", cascade="all, delete-orphan")
    performance_results = relationship("ApiPerformanceTestResult", back_populates="session", cascade="all, delete-orphan")

class ApiRequest(Base):
    """Individual API request captured or imported"""
    
    __tablename__ = "api_requests"
    
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("api_sessions.id"), nullable=False)
    test_step_id = Column(Integer, ForeignKey("test_steps.id"), nullable=True)  # Link to step if captured during test
    
    # Request details
    request_method = Column(String, nullable=False)  # GET, POST, PUT, DELETE, etc.
    request_url = Column(String, nullable=False)
    request_headers = Column(JSON)
    request_query_params = Column(JSON)
    request_body = Column(Text)  # JSON or raw body
    request_body_type = Column(String)  # application/json, text/plain, etc.
    
    # Response details
    response_status = Column(Integer)
    response_status_text = Column(String)
    response_headers = Column(JSON)
    response_body = Column(Text)  # JSON or raw body
    response_body_type = Column(String)
    response_time_ms = Column(Integer)  # Response time in milliseconds
    
    # Metadata
    resource_type = Column(String)  # fetch, xhr, document, etc.
    timestamp = Column(DateTime(timezone=True), server_default=func.now())
    request_index = Column(Integer)  # Order in which request was made
    
    # Replay tracking
    is_editable = Column(Boolean, default=True)
    last_replay_at = Column(DateTime(timezone=True))
    last_replay_status = Column(Integer)
    replay_count = Column(Integer, default=0)
    
    # Relationships
    session = relationship("ApiSession", back_populates="api_requests")
    test_step = relationship("TestStep", backref="api_requests")


class ApiPerformanceTestResult(Base):
    """Performance test results storage (JMeter-like load testing results)"""
    
    __tablename__ = "api_performance_results"
    
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("api_sessions.id"), nullable=False)
    test_name = Column(String, nullable=False)
    
    # Test Configuration
    concurrent_users = Column(Integer, nullable=False)
    total_requests_config = Column(Integer)  # Configured total requests
    duration_seconds_config = Column(Integer)  # Configured duration
    ramp_up_seconds = Column(Integer)
    think_time_ms = Column(Integer)
    
    # Results Summary
    executed_requests = Column(Integer, nullable=False)
    successful_requests = Column(Integer, nullable=False)
    failed_requests = Column(Integer, nullable=False)
    test_duration_ms = Column(Integer, nullable=False)
    
    # Performance Metrics
    requests_per_second = Column(JSON)  # Float - Changed to JSON for SQLite compatibility
    avg_response_time_ms = Column(JSON)  # Float
    min_response_time_ms = Column(Integer)
    max_response_time_ms = Column(Integer)
    median_response_time_ms = Column(JSON)  # Float
    p95_response_time_ms = Column(JSON)  # Float
    p99_response_time_ms = Column(JSON)  # Float
    error_rate_percent = Column(JSON)  # Float
    
    # Detailed Results (JSON) - Individual request results
    detailed_results = Column(JSON)
    
    # Metadata
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    created_by = Column(String)
    
    # Relationship
    session = relationship("ApiSession", back_populates="performance_results")


class SelfHealingConfig(Base):
    """Configuration for self-healing behavior"""
    
    __tablename__ = "self_healing_configs"
    
    id = Column(Integer, primary_key=True, index=True)
    test_suite_id = Column(Integer, ForeignKey("test_suites.id"), nullable=True)
    config_name = Column(String, nullable=False)
    
    # Healing Settings
    enabled = Column(Boolean, default=True)
    auto_update_on_success = Column(Boolean, default=False)  # Auto-update selectors after successful healing
    require_manual_approval = Column(Boolean, default=False)  # Default to auto-approval for faster healing
    max_healing_attempts = Column(Integer, default=5)  # Maximum attempts to find element
    healing_timeout_ms = Column(Integer, default=30000)  # Timeout for healing attempts
    
    # Strategy Settings
    use_ai_healing = Column(Boolean, default=True)  # Use AI to find best alternative
    use_similar_elements = Column(Boolean, default=True)  # Try similar elements
    use_xpath_alternatives = Column(Boolean, default=True)  # Try XPath alternatives
    use_text_content = Column(Boolean, default=True)  # Try finding by text content
    use_aria_labels = Column(Boolean, default=True)  # Try ARIA labels
    use_image_recognition = Column(Boolean, default=False)  # Use visual matching (expensive)
    
    # Confidence Thresholds
    min_confidence_score = Column(Integer, default=50)  # Minimum confidence to accept healing (0-100) - lowered for better compatibility
    ai_confidence_threshold = Column(Integer, default=80)  # Minimum AI confidence
    
    # Notification Settings
    notify_on_healing = Column(Boolean, default=True)
    notify_on_failure = Column(Boolean, default=True)
    notification_email = Column(String, nullable=True)
    
    # Learning Settings
    learn_from_corrections = Column(Boolean, default=True)  # Learn from manual corrections
    share_learnings = Column(Boolean, default=False)  # Share learnings across test suites
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    is_default = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    
    # Relationships
    test_suite = relationship("TestSuite", backref="self_healing_configs")


class SelfHealingEvent(Base):
    """Track self-healing events and results"""
    
    __tablename__ = "self_healing_events"
    
    id = Column(Integer, primary_key=True, index=True)
    test_run_id = Column(Integer, ForeignKey("test_runs.id"), nullable=False)
    test_step_id = Column(Integer, ForeignKey("test_steps.id"), nullable=False)
    config_id = Column(Integer, ForeignKey("self_healing_configs.id"), nullable=True)
    
    # Original Failure Info
    original_selector = Column(String, nullable=False)
    original_action = Column(String, nullable=False)
    failure_reason = Column(Text, nullable=False)
    failure_timestamp = Column(DateTime(timezone=True), server_default=func.now())
    
    # Healing Process
    healing_status = Column(String, default="pending")  # pending, in_progress, succeeded, failed, manual_review
    healing_started_at = Column(DateTime(timezone=True))
    healing_completed_at = Column(DateTime(timezone=True))
    healing_duration_ms = Column(Integer)
    attempts_made = Column(Integer, default=0)
    
    # Solution Found
    healed_selector = Column(String, nullable=True)  # New working selector
    healing_strategy = Column(String, nullable=True)  # Strategy that worked (ai, xpath, text, aria, etc.)
    confidence_score = Column(Integer, default=0)  # 0-100, confidence in the healing
    
    # AI Analysis
    ai_suggestions = Column(JSON)  # Array of AI-suggested alternatives with confidence scores
    strategies_tried = Column(JSON)  # Array of strategies attempted
    element_attributes = Column(JSON)  # Attributes of the healed element
    page_context = Column(JSON)  # Page context when healing occurred
    
    # Approval and Update Status
    approval_status = Column(String, default="pending")  # pending, approved, rejected, auto_applied
    approved_by = Column(String, nullable=True)
    approved_at = Column(DateTime(timezone=True))
    applied_to_test = Column(Boolean, default=False)  # Whether selector was updated in test
    
    # Effectiveness Tracking
    subsequent_runs = Column(Integer, default=0)  # How many times used after healing
    subsequent_successes = Column(Integer, default=0)  # How many times it succeeded
    success_rate = Column(Integer, default=0)  # Success rate percentage
    
    # Screenshots and Evidence
    failure_screenshot_id = Column(Integer, ForeignKey("screenshots.id"), nullable=True)
    success_screenshot_id = Column(Integer, ForeignKey("screenshots.id"), nullable=True)
    
    # Metadata
    notes = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # Relationships
    test_run = relationship("TestRun", back_populates="self_healing_events")
    test_step = relationship("TestStep", backref="self_healing_events")
    config = relationship("SelfHealingConfig", backref="healing_events")
    failure_screenshot = relationship("Screenshot", foreign_keys=[failure_screenshot_id])
    success_screenshot = relationship("Screenshot", foreign_keys=[success_screenshot_id])
    alternative_selectors = relationship("HealingAlternative", back_populates="healing_event", cascade="all, delete-orphan")


class HealingAlternative(Base):
    """Alternative selectors tried during healing"""
    
    __tablename__ = "healing_alternatives"
    
    id = Column(Integer, primary_key=True, index=True)
    healing_event_id = Column(Integer, ForeignKey("self_healing_events.id"), nullable=False)
    
    # Alternative Details
    selector = Column(String, nullable=False)
    strategy = Column(String, nullable=False)  # ai, xpath, css, text, aria, attribute, visual
    attempt_order = Column(Integer, nullable=False)  # Order in which it was tried
    
    # Result
    success = Column(Boolean, default=False)
    error_message = Column(Text, nullable=True)
    execution_time_ms = Column(Integer)
    
    # Confidence and Scoring
    confidence_score = Column(Integer, default=0)  # 0-100
    ai_confidence = Column(Integer, default=0)  # 0-100, if AI suggested this
    similarity_score = Column(Integer, default=0)  # 0-100, similarity to original element
    
    # Element Details
    element_found = Column(Boolean, default=False)
    element_attributes = Column(JSON)  # Attributes of the found element
    element_position = Column(JSON)  # Position/coordinates of element
    
    # Metadata
    tried_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    healing_event = relationship("SelfHealingEvent", back_populates="alternative_selectors")


class SelfHealingLearning(Base):
    """Learning data from self-healing to improve future healing"""
    
    __tablename__ = "self_healing_learnings"
    
    id = Column(Integer, primary_key=True, index=True)
    
    # Pattern Recognition
    original_selector_pattern = Column(String, nullable=False)  # Pattern of original selector
    healed_selector_pattern = Column(String, nullable=False)  # Pattern of healed selector
    transformation_rule = Column(JSON)  # Rule for transformation
    
    # Context
    element_type = Column(String)  # button, input, link, etc.
    page_pattern = Column(String)  # URL pattern where this applies
    action_type = Column(String)  # click, type, etc.
    
    # Effectiveness
    times_applied = Column(Integer, default=1)
    success_count = Column(Integer, default=0)
    failure_count = Column(Integer, default=0)
    success_rate = Column(Integer, default=0)  # Percentage
    
    # Learning Metadata
    first_learned_at = Column(DateTime(timezone=True), server_default=func.now())
    last_used_at = Column(DateTime(timezone=True))
    last_updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    confidence_trend = Column(JSON)  # Array of confidence scores over time
    
    # Sharing
    is_global = Column(Boolean, default=False)  # Shared across all tests
    created_by_test_suite_id = Column(Integer, ForeignKey("test_suites.id"), nullable=True)
    
    # Relationships
    test_suite = relationship("TestSuite", backref="healing_learnings")


# ============================================================================
# TEST MODULES - Reusable test components (prerequisites like Login, Setup)
# ============================================================================

class TestModule(Base):
    """
    Reusable test modules that can be referenced by multiple test suites.
    
    Use cases:
    - Login module: Shared login steps that multiple tests need
    - Setup module: Common setup steps (navigate, set preferences)
    - Teardown module: Common cleanup steps (logout, clear data)
    
    Example:
        Login Module:
            name: "Standard Login"
            natural_language_prompt: "Navigate to login page, enter username 'testuser' 
                                     and password 'password123', click login button"
            
        Test Suite "Create Order":
            prerequisite_module_ids: [login_module_id]
            natural_language_prompt: "Go to orders page, click Create New, fill form..."
            
    When the test suite runs, it executes:
        1. Login Module steps (prerequisite)
        2. Create Order steps (main test)
    
    Modules can also have their own prerequisites (e.g., "env_selection" module depends on "login" module).
    When loading prerequisites, the system recursively expands the chain and deduplicates by module ID.
    """
    
    __tablename__ = "test_modules"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)  # e.g., "Standard Login", "Admin Login", "Setup Environment"
    description = Column(Text)  # What this module does
    module_type = Column(String, default="prerequisite")  # prerequisite, setup, teardown, utility
    
    # Configuration
    target_url_pattern = Column(String)  # URL pattern where this module is applicable
    natural_language_prompt = Column(Text, nullable=False)  # Instructions for the module
    structured_steps = Column(JSON)  # Pre-generated steps (optional, for performance)
    
    # Prerequisite modules - Modules that this module depends on (run before this module's steps)
    # This enables chaining: If "env_selection" depends on "login", and a suite uses "env_selection",
    # the system will automatically include "login" steps first (with deduplication)
    prerequisite_module_ids = Column(JSON)  # Array of module IDs to run first
    
    # Parameters - Allow variable substitution in modules
    # e.g., {{username}}, {{password}} that test suites can override
    parameters = Column(JSON)  # Array of parameter definitions [{name, default_value, description}]
    
    # Metadata
    is_active = Column(Boolean, default=True)
    is_public = Column(Boolean, default=True)  # Can all test suites use this module?
    created_by = Column(String)
    usage_count = Column(Integer, default=0)
    last_used_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # Execution metadata
    avg_execution_time_ms = Column(Integer)  # Average time to execute
    success_rate = Column(Integer, default=100)  # Percentage


# Association table for TestSuite -> TestModule (prerequisites)
suite_module_prerequisites = Table(
    'suite_module_prerequisites',
    Base.metadata,
    Column('suite_id', Integer, ForeignKey('test_suites.id'), primary_key=True),
    Column('module_id', Integer, ForeignKey('test_modules.id'), primary_key=True),
    Column('execution_order', Integer, default=1),  # Order in which prerequisites run
    Column('parameter_overrides', JSON)  # Override module parameters per suite
)


# ============================================================================
# TEST SUITE GROUPS - Organize and batch-execute multiple test suites
# ============================================================================

class TestSuiteGroup(Base):
    """
    Group multiple test suites for organization and batch execution.
    
    Use cases:
    - "Login Tests" group: All login-related test suites
    - "Purchase Flow" group: All suites related to purchase functionality
    - "Regression Suite" group: All critical tests to run on each release
    - "Sprint 42 Tests" group: All tests for a specific sprint
    
    Features:
    - Execute all suites in a group sequentially
    - Track group-level statistics
    - Share configuration across suites in a group
    """
    
    __tablename__ = "test_suite_groups"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)  # e.g., "Purchase Flow Tests", "Login Suite"
    description = Column(Text)
    
    # Categorization
    group_type = Column(String, default="feature")  # feature, regression, smoke, sprint, release
    priority = Column(Integer, default=5)  # 1-10, 1 being highest priority
    tags = Column(JSON)  # Array of tags for filtering
    
    # Execution settings
    execution_order = Column(String, default="sequential")  # sequential, parallel
    stop_on_failure = Column(Boolean, default=False)  # Stop group execution if one suite fails
    default_target_url = Column(String)  # Default URL for suites in this group
    
    # Shared settings for all suites in the group
    shared_module_ids = Column(JSON)  # Modules to run before ALL suites in this group
    shared_browser_type = Column(String)  # chromium, chrome, firefox, edge
    shared_automation_framework = Column(String)  # playwright, selenium
    
    # Metadata
    is_active = Column(Boolean, default=True)
    created_by = Column(String)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # Statistics
    total_suites = Column(Integer, default=0)
    last_executed_at = Column(DateTime(timezone=True))
    last_execution_status = Column(String)  # passed, failed, partial
    execution_count = Column(Integer, default=0)
    
    # Relationships
    suites = relationship("TestSuite", secondary="group_suite_membership", back_populates="groups")


# Association table for TestSuiteGroup <-> TestSuite (many-to-many)
group_suite_membership = Table(
    'group_suite_membership',
    Base.metadata,
    Column('group_id', Integer, ForeignKey('test_suite_groups.id'), primary_key=True),
    Column('suite_id', Integer, ForeignKey('test_suites.id'), primary_key=True),
    Column('execution_order', Integer, default=1),  # Order within the group
    Column('is_enabled', Boolean, default=True),  # Can disable suite temporarily
    Column('added_at', DateTime(timezone=True), server_default=func.now())
)


class GroupExecutionRun(Base):
    """Track execution of an entire test suite group"""
    
    __tablename__ = "group_execution_runs"
    
    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("test_suite_groups.id"), nullable=False)
    
    # Execution info
    target_url = Column(String, nullable=False)
    status = Column(String, default="pending")  # pending, running, completed, failed, stopped
    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))
    
    # Results summary
    total_suites = Column(Integer, default=0)
    passed_suites = Column(Integer, default=0)
    failed_suites = Column(Integer, default=0)
    skipped_suites = Column(Integer, default=0)
    
    # Individual test run IDs for each suite
    test_run_ids = Column(JSON)  # Array of test run IDs [{suite_id, test_run_id, status}]
    
    # Configuration used
    browser_type = Column(String)
    automation_framework = Column(String)
    stop_on_failure = Column(Boolean, default=False)
    
    # Metadata
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    triggered_by = Column(String)
    
    # Relationships
    group = relationship("TestSuiteGroup", backref="execution_runs")


class GlobalConfig(Base):
    """
    Global configuration settings for the iQAP system.
    Uses singleton pattern - only one row should exist with id=1.
    """
    __tablename__ = "global_configs"
    
    id = Column(Integer, primary_key=True, index=True)
    
    # Test Execution Settings
    stop_on_failure = Column(Boolean, default=True)  # Default ON - stop test execution on first failure
    
    # Other global settings can be added here
    default_browser_type = Column(String, default="chromium")
    default_headless = Column(Boolean, default=True)
    default_timeout_ms = Column(Integer, default=30000)
    
    # Metadata
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())