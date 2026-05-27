from pydantic import BaseModel, HttpUrl, ConfigDict
from typing import List, Optional, Dict, Any
from datetime import datetime

# Test Run Schemas
class TestRunCreate(BaseModel):
    target_url: str
    natural_language_prompt: str
    # Automation framework settings
    automation_framework: str = "playwright"  # "playwright" | "selenium"
    browser_type: str = "chromium"  # "chromium" | "chrome" | "firefox" | "edge" | "safari"
    test_source: str = "ai_generated"  # "ai_generated" | "manual_upload"
    uploaded_test_file_id: Optional[int] = None  # Link to uploaded test
    # Visual regression settings
    enable_visual_regression: bool = True  # Enable by default
    visual_regression_config_id: Optional[int] = None
    auto_create_baselines: bool = False  # Disable auto-create baselines by default
    baseline_name_prefix: Optional[str] = None
    # API testing settings
    enable_api_testing: bool = False  # Disabled by default to avoid overhead
    # Self-healing settings
    enable_self_healing: bool = True  # Enabled by default for better test resilience
    self_healing_config_id: Optional[int] = None

class TestStepStructured(BaseModel):
    model_config = ConfigDict(extra="allow")

    action: str  # goto, click, type, wait, assert, etc.
    node_identifier: Optional[str] = None
    source_identifier: Optional[str] = None
    target_identifier: Optional[str] = None
    selector: Optional[str] = None
    key: Optional[str] = None
    keys: Optional[str] = None
    value: Optional[str] = None
    url: Optional[str] = None
    timeout: Optional[int] = None
    description: Optional[str] = None
    selection_mode: Optional[str] = None
    test_case_group: Optional[str] = None  # e.g., "Positive Login Test", "Invalid Credentials Test"
    test_case_type: Optional[str] = None  # e.g., "positive", "negative", "boundary"
    # Selenium-specific fields for code execution
    selenium_code: Optional[str] = None
    language: Optional[str] = None
    framework: Optional[str] = None
    browser_type: Optional[str] = None
    dependencies: Optional[List[str]] = None
    test_methods: Optional[List[str]] = None

class TestRunUpdate(BaseModel):
    status: Optional[str] = None
    structured_steps: Optional[List[TestStepStructured]] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    # Visual regression settings
    enable_visual_regression: Optional[bool] = None
    visual_regression_config_id: Optional[int] = None
    auto_create_baselines: Optional[bool] = None
    baseline_name_prefix: Optional[str] = None
    # API testing settings
    enable_api_testing: Optional[bool] = None
    # Self-healing settings
    enable_self_healing: Optional[bool] = None
    self_healing_config_id: Optional[int] = None

# Step Schemas
class TestStepCreate(BaseModel):
    test_run_id: int
    step_number: int
    action: str
    description: Optional[str] = None
    node_identifier: Optional[str] = None
    selector: Optional[str] = None
    key: Optional[str] = None
    keys: Optional[str] = None
    value: Optional[str] = None
    selection_mode: Optional[str] = None
    expected_result: Optional[str] = None

class TestStepUpdate(BaseModel):
    status: Optional[str] = None
    actual_result: Optional[str] = None
    error_message: Optional[str] = None
    execution_time_ms: Optional[int] = None
    executed_at: Optional[datetime] = None

class TestStepEdit(BaseModel):
    """Schema for editing test step content (action, description, selector, value, etc.)"""
    action: Optional[str] = None
    description: Optional[str] = None
    node_identifier: Optional[str] = None
    selector: Optional[str] = None
    key: Optional[str] = None
    keys: Optional[str] = None
    value: Optional[str] = None
    url: Optional[str] = None  # URL for goto/navigation actions
    timeout: Optional[int] = None  # Timeout for wait actions
    selection_mode: Optional[str] = None
    expected_result: Optional[str] = None
    test_case_group: Optional[str] = None
    test_case_type: Optional[str] = None
    # Selenium-specific fields
    selenium_code: Optional[str] = None
    language: Optional[str] = None
    framework: Optional[str] = None
    browser_type: Optional[str] = None
    # Extra parameters for special actions (gojs_drag, gojs_click, etc.)
    extra_params: Optional[str] = None  # JSON string with source_identifier, target_identifier, etc.

class TestStepCreateNew(BaseModel):
    """Schema for creating a new test step"""
    test_run_id: int
    step_number: int
    action: str
    description: Optional[str] = None
    node_identifier: Optional[str] = None
    selector: Optional[str] = None
    key: Optional[str] = None
    keys: Optional[str] = None
    value: Optional[str] = None
    url: Optional[str] = None  # URL for goto/navigation actions
    timeout: Optional[int] = None  # Timeout for wait actions
    selection_mode: Optional[str] = None
    expected_result: Optional[str] = None
    test_case_group: Optional[str] = None
    test_case_type: Optional[str] = None
    # Selenium-specific fields
    selenium_code: Optional[str] = None
    language: Optional[str] = None
    framework: Optional[str] = None
    browser_type: Optional[str] = None
    # Extra parameters for special actions (gojs_drag, gojs_click, etc.)
    extra_params: Optional[str] = None  # JSON string with source_identifier, target_identifier, etc.

class TestStepReorder(BaseModel):
    """Schema for reordering a test step"""
    model_config = ConfigDict(from_attributes=True)
    
    step_id: int
    step_number: int

class TestStepReorderRequest(BaseModel):
    """Request body for reordering test steps"""
    step_orders: List[TestStepReorder]

class TestStepResponse(BaseModel):
    id: int
    step_number: int
    action: str
    description: Optional[str]
    node_identifier: Optional[str] = None
    source_identifier: Optional[str] = None
    target_identifier: Optional[str] = None
    selector: Optional[str]
    key: Optional[str] = None
    keys: Optional[str] = None
    value: Optional[str]
    url: Optional[str] = None  # URL for goto/navigation actions
    timeout: Optional[int] = None  # Timeout for wait actions
    selection_mode: Optional[str] = None
    expected_result: Optional[str]
    actual_result: Optional[str]
    status: str
    error_message: Optional[str]
    execution_time_ms: Optional[int]
    executed_at: Optional[datetime]
    # Test case grouping fields
    test_case_group: Optional[str] = None
    test_case_type: Optional[str] = None
    # Selenium-specific fields
    selenium_code: Optional[str] = None
    language: Optional[str] = None
    framework: Optional[str] = None
    browser_type: Optional[str] = None
    # Prerequisite step marker (used to prevent duplication when saving back to suite)
    is_prerequisite: Optional[bool] = False
    extra_params: Optional[str] = None  # JSON string with additional parameters

    model_config = ConfigDict(from_attributes=True)

# Screenshot Schemas
class ScreenshotCreate(BaseModel):
    test_run_id: int
    test_step_id: Optional[int] = None
    filename: Optional[str] = None
    base64_data: Optional[bytes] = None
    capture_type: str = "step"
    width: Optional[int] = None
    height: Optional[int] = None

class ScreenshotResponse(BaseModel):
    id: int
    filename: Optional[str]
    base64_data: Optional[str]  # Base64 encoded string for frontend
    capture_type: str
    width: Optional[int]
    height: Optional[int]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

# Full Test Run Response
class TestRunResponse(BaseModel):
    id: int
    target_url: str
    natural_language_prompt: str
    structured_steps: Optional[List[TestStepStructured]]
    status: str
    created_at: datetime
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    error_message: Optional[str]
    steps: List[TestStepResponse] = []
    # Automation framework settings
    automation_framework: Optional[str] = "playwright"
    browser_type: Optional[str] = "chromium"
    test_source: Optional[str] = "ai_generated"
    uploaded_test_file_id: Optional[int] = None
    # API testing settings
    enable_api_testing: Optional[bool] = False

    model_config = ConfigDict(from_attributes=True)

# WebSocket Message Schemas
class WebSocketMessage(BaseModel):
    type: str  # "status", "step_update", "screenshot", "log", "error", "complete"
    data: Dict[str, Any]
    timestamp: datetime

class LogMessage(BaseModel):
    level: str  # "info", "warning", "error", "debug"
    message: str
    step_id: Optional[int] = None
    timestamp: datetime

class ExecutionLogResponse(BaseModel):
    id: int
    test_run_id: int
    test_step_id: Optional[int] = None
    log_level: str
    message: str
    timestamp: datetime
    context_data: Optional[Dict[str, Any]] = None
    
    model_config = ConfigDict(from_attributes=True)

# LLM Response Schema
class LLMResponse(BaseModel):
    steps: List[TestStepStructured]
    reasoning: Optional[str] = None

# Test Summary Schema
class TestSummary(BaseModel):
    test_run: TestRunResponse
    total_steps: int
    passed_steps: int
    failed_steps: int
    skipped_steps: int
    execution_time_ms: int
    success_rate: float
    screenshots: List[ScreenshotResponse] = []

# Test Suite Schemas
class TestSuiteCreate(BaseModel):
    name: str
    description: Optional[str] = None
    suite_type: str = "feature"  # regression, feature, smoke, integration
    category: str = "general"
    tags: List[str] = []
    target_url_pattern: Optional[str] = None
    natural_language_prompt: str
    structured_steps: Optional[List[TestStepStructured]] = None
    is_public: bool = False
    prerequisite_module_ids: Optional[List[int]] = None  # Modules to run before this suite
    stop_on_failure: Optional[bool] = None  # None = inherit from global, True/False = override

class TestSuiteUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    suite_type: Optional[str] = None
    category: Optional[str] = None
    tags: Optional[List[str]] = None
    target_url_pattern: Optional[str] = None
    natural_language_prompt: Optional[str] = None
    structured_steps: Optional[List[TestStepStructured]] = None
    is_public: Optional[bool] = None
    prerequisite_module_ids: Optional[List[int]] = None  # Update prerequisite modules
    stop_on_failure: Optional[bool] = None  # None = inherit from global, True/False = override

class TestSuiteResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    suite_type: str
    category: str
    tags: List[str]
    target_url_pattern: Optional[str]
    natural_language_prompt: str
    structured_steps: Optional[List[TestStepStructured]] = None
    structured_step_count: Optional[int] = None
    is_public: bool
    created_by: Optional[str]
    usage_count: int
    last_used_at: Optional[datetime]
    created_at: datetime
    updated_at: Optional[datetime]
    prerequisite_module_ids: Optional[List[int]] = None  # Modules to run before this suite
    stop_on_failure: Optional[bool] = None  # None = inherit from global, True/False = override

    model_config = ConfigDict(from_attributes=True)

class TestSuiteUsage(BaseModel):
    suite_id: int
    target_url: str  # Specific URL to run the suite against

# Visual Regression Schemas
class VisualBaselineCreate(BaseModel):
    test_suite_id: Optional[int] = None
    baseline_name: str
    url_pattern: str
    viewport_width: int = 1280
    viewport_height: int = 720
    selector: Optional[str] = None
    full_page: bool = True
    element_selectors: Optional[List[str]] = None
    ignore_regions: Optional[List[Dict[str, Any]]] = None
    baseline_metadata: Optional[Dict[str, Any]] = None

class VisualBaselineResponse(BaseModel):
    id: int
    test_suite_id: Optional[int]
    baseline_name: str
    url_pattern: str
    target_domain: str
    viewport_width: int
    viewport_height: int
    selector: Optional[str]
    full_page: bool
    screenshot_hash: str
    element_selectors: Optional[List[str]]
    ignore_regions: Optional[List[Dict[str, Any]]]
    baseline_metadata: Optional[Dict[str, Any]]
    created_at: datetime
    updated_at: Optional[datetime]
    created_by: Optional[str]
    is_active: bool
    
    model_config = ConfigDict(from_attributes=True)

class VisualRegressionResponse(BaseModel):
    id: int
    test_run_id: int
    test_step_id: Optional[int]
    baseline_id: int
    similarity_score: int
    difference_percentage: int
    status: str
    severity: str
    differences_found: Optional[List[Dict[str, Any]]]
    # Stored as an array of strings in the DB (anomaly types); reflect that here
    anomalies_detected: Optional[List[str]]
    elements_affected: Optional[List[Dict[str, Any]]]
    ai_analysis: Optional[Dict[str, Any]]
    confidence_score: int
    created_at: datetime
    reviewed_at: Optional[datetime]
    reviewed_by: Optional[str]
    review_notes: Optional[str]
    
    # Computed field for convenience
    @property
    def anomalies_count(self) -> int:
        return len(self.anomalies_detected) if self.anomalies_detected else 0
    
    model_config = ConfigDict(from_attributes=True)

class VisualAnomalyResponse(BaseModel):
    id: int
    visual_regression_id: int
    anomaly_type: str
    severity: str
    confidence: int
    bounding_box: Optional[Dict[str, Any]]
    element_selector: Optional[str]
    affected_elements: Optional[List[Dict[str, Any]]]
    description: str
    expected_value: Optional[str]
    actual_value: Optional[str]
    context: Optional[Dict[str, Any]]
    suggested_fix: Optional[str]
    created_at: datetime
    resolved_at: Optional[datetime]
    resolution_notes: Optional[str]
    
    model_config = ConfigDict(from_attributes=True)

class VisualRegressionConfigCreate(BaseModel):
    test_suite_id: Optional[int] = None
    config_name: str
    similarity_threshold: int = 98
    difference_threshold: int = 2
    detect_layout_shifts: bool = True
    detect_overlapping_elements: bool = True
    detect_color_changes: bool = True
    detect_font_changes: bool = True
    detect_missing_elements: bool = True
    detect_extra_elements: bool = True
    ai_analysis_enabled: bool = True
    ai_confidence_threshold: int = 70
    ignore_dynamic_content: bool = True
    ignore_timestamps: bool = True
    ignore_ads: bool = True
    custom_ignore_selectors: Optional[List[str]] = None
    alert_on_critical: bool = True
    alert_on_high: bool = False
    alert_email: Optional[str] = None
    is_default: bool = False
    is_active: bool = True

class VisualRegressionConfigResponse(BaseModel):
    id: int
    test_suite_id: Optional[int]
    config_name: str
    similarity_threshold: int
    difference_threshold: int
    detect_layout_shifts: bool
    detect_overlapping_elements: bool
    detect_color_changes: bool
    detect_font_changes: bool
    detect_missing_elements: bool
    detect_extra_elements: bool
    ai_analysis_enabled: bool
    ai_confidence_threshold: int
    ignore_dynamic_content: bool
    ignore_timestamps: bool
    ignore_ads: bool
    custom_ignore_selectors: Optional[List[str]]
    alert_on_critical: bool
    alert_on_high: bool
    alert_email: Optional[str]
    created_at: datetime
    updated_at: Optional[datetime]
    is_default: bool
    is_active: bool
    
    model_config = ConfigDict(from_attributes=True)

class VisualRegressionAnalysisRequest(BaseModel):
    test_run_id: int
    baseline_id: int
    current_screenshot_base64: str
    config_id: Optional[int] = None
    step_id: Optional[int] = None

class VisualRegressionAnalysisResult(BaseModel):
    similarity_score: int
    difference_percentage: int
    visual_regression_id: Optional[int] = None
    anomalies_found: List[VisualAnomalyResponse] = []
    differences_found: List[Dict[str, Any]] = []
    ai_analysis: Optional[Dict[str, Any]] = None
    confidence_score: int
    status: str
    severity: str

class VisualRegressionSummary(BaseModel):
    total_baselines: int
    total_regressions: int
    critical_issues: int
    high_issues: int
    medium_issues: int
    low_issues: int
    resolved_issues: int
    pending_review: int
    success_rate: float
    visual_regression_enabled: bool = True
    message: Optional[str] = None

# Root Cause Analysis Schemas
class RCAEvidenceCreate(BaseModel):
    evidence_type: str
    file_path: Optional[str] = None
    content: Optional[str] = None
    evidence_metadata: Optional[Dict[str, Any]] = None
    collection_method: str = "automatic"
    file_size_bytes: Optional[int] = None
    mime_type: Optional[str] = None

class RCAEvidenceResponse(BaseModel):
    id: int
    rca_id: int
    evidence_type: str
    file_path: Optional[str]
    content: Optional[str]
    evidence_metadata: Optional[Dict[str, Any]]
    collected_at: datetime
    collection_method: str
    file_size_bytes: Optional[int]
    mime_type: Optional[str]
    analyzed: bool
    analysis_results: Optional[Dict[str, Any]]
    
    model_config = ConfigDict(from_attributes=True)

class RCAInsightCreate(BaseModel):
    insight_type: str
    title: str
    description: str
    severity: str = "medium"
    confidence: int = 0
    evidence_ids: Optional[List[str]] = None  # Changed from List[int] to List[str] - stores evidence type names
    source_location: Optional[Dict[str, Any]] = None
    suggested_action: Optional[str] = None
    code_snippet: Optional[str] = None
    documentation_links: Optional[List[str]] = None

class RCAInsightResponse(BaseModel):
    id: int
    rca_id: int
    insight_type: str
    title: str
    description: str
    severity: str
    confidence: int
    evidence_ids: Optional[List[str]]  # Changed from List[int] to List[str] - stores evidence type names
    source_location: Optional[Dict[str, Any]]
    suggested_action: Optional[str]
    code_snippet: Optional[str]
    documentation_links: Optional[List[str]]
    created_at: datetime
    
    model_config = ConfigDict(from_attributes=True)

class RootCauseAnalysisCreate(BaseModel):
    test_run_id: int
    test_step_id: Optional[int] = None

class RootCauseAnalysisResponse(BaseModel):
    id: int
    test_run_id: int
    test_step_id: Optional[int]
    status: str
    analysis_started_at: Optional[datetime]
    analysis_completed_at: Optional[datetime]
    root_cause_summary: Optional[str]
    error_classification: Optional[str]
    confidence_score: int
    likely_causes: Optional[List[Dict[str, Any]]]
    suggested_fixes: Optional[List[Dict[str, Any]]]
    prevention_tips: Optional[List[Dict[str, Any]]]
    related_documentation: Optional[List[Dict[str, Any]]]
    ai_model_used: Optional[str]
    analysis_duration_ms: Optional[int]
    evidence_processed: Optional[List[str]]
    created_at: datetime
    updated_at: Optional[datetime]
    evidence_items: List[RCAEvidenceResponse] = []
    insights: List[RCAInsightResponse] = []
    
    model_config = ConfigDict(from_attributes=True)

class RCAAnalysisRequest(BaseModel):
    test_run_id: int
    test_step_id: Optional[int] = None
    trigger_reason: str = "test_failure"  # test_failure, manual_request, scheduled
    collect_evidence: bool = True
    evidence_types: Optional[List[str]] = None  # If None, collect all available evidence

class RCAAnalysisStatus(BaseModel):
    rca_id: int
    status: str
    progress_percentage: int
    current_stage: str  # collecting_evidence, analyzing_evidence, generating_insights, completed
    estimated_completion_time: Optional[datetime]
    evidence_collected: int
    evidence_analyzed: int
    insights_generated: int

# API Testing Schemas
class ApiRequestResponse(BaseModel):
    id: int
    session_id: int
    test_step_id: Optional[int]
    request_method: str
    request_url: str
    request_headers: Optional[Dict[str, Any]]
    request_query_params: Optional[Dict[str, Any]]
    request_body: Optional[str]
    request_body_type: Optional[str]
    response_status: Optional[int]
    response_status_text: Optional[str]
    response_headers: Optional[Dict[str, Any]]
    response_body: Optional[str]
    response_body_type: Optional[str]
    response_time_ms: Optional[int]
    resource_type: Optional[str]
    timestamp: datetime
    request_index: Optional[int]
    is_editable: bool
    last_replay_at: Optional[datetime]
    last_replay_status: Optional[int]
    replay_count: int
    
    model_config = ConfigDict(from_attributes=True)

class ApiSessionResponse(BaseModel):
    id: int
    test_run_id: Optional[int]
    session_name: str
    source_type: str
    environment_data: Optional[Dict[str, Any]]
    base_url: Optional[str]
    description: Optional[str]
    total_requests: int
    successful_requests: int
    failed_requests: int
    created_at: datetime
    updated_at: Optional[datetime]
    created_by: Optional[str]
    
    model_config = ConfigDict(from_attributes=True)

class ApiSessionWithRequestsResponse(ApiSessionResponse):
    api_requests: List[ApiRequestResponse] = []

class ApiRequestCreate(BaseModel):
    request_method: str
    request_url: str
    request_headers: Optional[Dict[str, Any]] = None
    request_query_params: Optional[Dict[str, Any]] = None
    request_body: Optional[str] = None
    request_body_type: Optional[str] = None

class ApiRequestUpdate(BaseModel):
    request_method: Optional[str] = None
    request_url: Optional[str] = None
    request_headers: Optional[Dict[str, Any]] = None
    request_query_params: Optional[Dict[str, Any]] = None
    request_body: Optional[str] = None
    request_body_type: Optional[str] = None

class ApiReplayRequest(BaseModel):
    request_ids: List[int]
    concurrency: int = 1  # Number of parallel requests
    use_environment: bool = True  # Use captured environment (cookies, headers)
    custom_headers: Optional[Dict[str, str]] = None  # Override headers

class ApiReplayResult(BaseModel):
    request_id: int
    success: bool
    status_code: Optional[int]
    response_time_ms: int
    error_message: Optional[str]
    response_body: Optional[str]

class ApiReplayResponse(BaseModel):
    session_id: int
    total_requests: int
    successful: int
    failed: int
    total_time_ms: int
    results: List[ApiReplayResult]

class ApiPerformanceTestConfig(BaseModel):
    """Performance testing configuration (JMeter-like)"""
    request_ids: List[int]
    concurrent_users: int = 10  # Number of concurrent users
    duration_seconds: Optional[int] = None  # Run for N seconds
    total_requests: Optional[int] = None  # Or run for N total requests
    ramp_up_seconds: int = 0  # Gradually increase load
    think_time_ms: int = 0  # Delay between requests per user
    use_environment: bool = True

class ApiPerformanceTestResult(BaseModel):
    """Performance test results with metrics"""
    session_id: int
    test_config: ApiPerformanceTestConfig
    # Summary
    total_requests: int
    successful: int
    failed: int
    duration_ms: int
    # Performance metrics
    requests_per_second: float
    avg_response_time_ms: float
    min_response_time_ms: int
    max_response_time_ms: int
    median_response_time_ms: float
    p95_response_time_ms: float
    p99_response_time_ms: float
    error_rate_percent: float
    # Detailed results
    results: List[ApiReplayResult]

class PostmanCollectionExport(BaseModel):
    collection_name: str
    collection_description: Optional[str] = None

class PostmanCollectionImport(BaseModel):
    collection_json: Dict[str, Any]
    session_name: Optional[str] = None
    created_by: Optional[str] = None

# Self-Healing Schemas
class SelfHealingConfigCreate(BaseModel):
    config_name: str
    test_suite_id: Optional[int] = None
    enabled: bool = True
    auto_update_on_success: bool = False
    require_manual_approval: bool = True
    max_healing_attempts: int = 5
    healing_timeout_ms: int = 30000
    use_ai_healing: bool = True
    use_similar_elements: bool = True
    use_xpath_alternatives: bool = True
    use_text_content: bool = True
    use_aria_labels: bool = True
    use_image_recognition: bool = False
    min_confidence_score: int = 50
    ai_confidence_threshold: int = 80
    notify_on_healing: bool = True
    notify_on_failure: bool = True
    notification_email: Optional[str] = None
    learn_from_corrections: bool = True
    share_learnings: bool = False
    is_default: bool = False
    is_active: bool = True

class SelfHealingConfigUpdate(BaseModel):
    config_name: Optional[str] = None
    enabled: Optional[bool] = None
    auto_update_on_success: Optional[bool] = None
    require_manual_approval: Optional[bool] = None
    max_healing_attempts: Optional[int] = None
    healing_timeout_ms: Optional[int] = None
    use_ai_healing: Optional[bool] = None
    use_similar_elements: Optional[bool] = None
    use_xpath_alternatives: Optional[bool] = None
    use_text_content: Optional[bool] = None
    use_aria_labels: Optional[bool] = None
    use_image_recognition: Optional[bool] = None
    min_confidence_score: Optional[int] = None
    ai_confidence_threshold: Optional[int] = None
    notify_on_healing: Optional[bool] = None
    notify_on_failure: Optional[bool] = None
    notification_email: Optional[str] = None
    learn_from_corrections: Optional[bool] = None
    share_learnings: Optional[bool] = None
    is_default: Optional[bool] = None
    is_active: Optional[bool] = None

class SelfHealingConfigResponse(BaseModel):
    id: int
    config_name: str
    test_suite_id: Optional[int]
    enabled: bool
    auto_update_on_success: bool
    require_manual_approval: bool
    max_healing_attempts: int
    healing_timeout_ms: int
    use_ai_healing: bool
    use_similar_elements: bool
    use_xpath_alternatives: bool
    use_text_content: bool
    use_aria_labels: bool
    use_image_recognition: bool
    min_confidence_score: int
    ai_confidence_threshold: int
    notify_on_healing: bool
    notify_on_failure: bool
    notification_email: Optional[str]
    learn_from_corrections: bool
    share_learnings: bool
    created_at: datetime
    updated_at: Optional[datetime]
    is_default: bool
    is_active: bool
    
    model_config = ConfigDict(from_attributes=True)

class SelfHealingEventResponse(BaseModel):
    id: int
    test_run_id: int
    test_step_id: int
    config_id: Optional[int]
    original_selector: str
    original_action: str
    failure_reason: str
    healing_status: str
    healing_started_at: Optional[datetime]
    healing_completed_at: Optional[datetime]
    healing_duration_ms: Optional[int]
    attempts_made: int
    healed_selector: Optional[str]
    healing_strategy: Optional[str]
    confidence_score: int
    ai_suggestions: Optional[List[Dict[str, Any]]]
    approval_status: str
    approved_by: Optional[str]
    approved_at: Optional[datetime]
    applied_to_test: bool
    subsequent_runs: int
    subsequent_successes: int
    success_rate: int
    notes: Optional[str]
    created_at: datetime
    # Enriched fields from test_steps
    step_description: Optional[str] = None
    step_number: Optional[int] = None
    
    model_config = ConfigDict(from_attributes=True)

class HealingAlternativeResponse(BaseModel):
    id: int
    healing_event_id: int
    selector: str
    strategy: str
    attempt_order: int
    success: bool
    error_message: Optional[str]
    execution_time_ms: Optional[int]
    confidence_score: int
    ai_confidence: int
    similarity_score: int
    element_found: bool
    element_attributes: Optional[Dict[str, Any]]
    tried_at: datetime
    
    model_config = ConfigDict(from_attributes=True)

class SelfHealingEventWithAlternatives(SelfHealingEventResponse):
    alternatives: List[HealingAlternativeResponse] = []

class HealingApprovalRequest(BaseModel):
    approved_by: str
    apply_to_test: bool = True

class HealingRejectionRequest(BaseModel):
    rejected_by: str
    reason: Optional[str] = None

class SelfHealingStatsResponse(BaseModel):
    total_events: int
    successful_healings: int
    failed_healings: int
    success_rate: float
    pending_approvals: int
    approved: int
    rejected: int
    auto_applied: int
    average_confidence: float
    average_duration_ms: int
    by_strategy: List[Dict[str, Any]]
    recent_events: List[Dict[str, Any]]

class SelfHealingLearningResponse(BaseModel):
    id: int
    original_selector_pattern: str
    healed_selector_pattern: str
    transformation_rule: Optional[Dict[str, Any]]
    element_type: Optional[str]
    page_pattern: Optional[str]
    action_type: Optional[str]
    times_applied: int
    success_count: int
    failure_count: int
    success_rate: int
    first_learned_at: datetime
    last_used_at: Optional[datetime]
    is_global: bool
    
    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# TEST MODULES - Reusable test components (prerequisites like Login, Setup)
# ============================================================================

class ModuleParameterDefinition(BaseModel):
    """Definition for a module parameter that can be overridden"""
    name: str  # e.g., "username", "password"
    default_value: Optional[str] = None  # Default value if not overridden
    description: Optional[str] = None  # What this parameter is for
    required: bool = False  # Is this parameter required?

class TestModuleCreate(BaseModel):
    name: str
    description: Optional[str] = None
    module_type: str = "prerequisite"  # prerequisite, setup, teardown, utility
    target_url_pattern: Optional[str] = None
    natural_language_prompt: str
    structured_steps: Optional[List[TestStepStructured]] = None
    parameters: Optional[List[ModuleParameterDefinition]] = None
    prerequisite_module_ids: Optional[List[int]] = None  # Modules this module depends on
    is_active: bool = True
    is_public: bool = True

class TestModuleUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    module_type: Optional[str] = None
    target_url_pattern: Optional[str] = None
    natural_language_prompt: Optional[str] = None
    structured_steps: Optional[List[TestStepStructured]] = None
    parameters: Optional[List[ModuleParameterDefinition]] = None
    prerequisite_module_ids: Optional[List[int]] = None  # Update module prerequisites
    is_active: Optional[bool] = None
    is_public: Optional[bool] = None

class TestModuleResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    module_type: str
    target_url_pattern: Optional[str]
    natural_language_prompt: str
    structured_steps: Optional[List[TestStepStructured]]
    parameters: Optional[List[ModuleParameterDefinition]]
    prerequisite_module_ids: Optional[List[int]] = None  # Modules this module depends on
    is_active: bool
    is_public: bool
    created_by: Optional[str]
    usage_count: int
    last_used_at: Optional[datetime]
    created_at: datetime
    updated_at: Optional[datetime]
    avg_execution_time_ms: Optional[int]
    success_rate: int
    
    model_config = ConfigDict(from_attributes=True)

class TestModuleBrief(BaseModel):
    """Brief version of TestModule for listing and selection"""
    id: int
    name: str
    description: Optional[str]
    module_type: str
    usage_count: int
    is_active: bool
    
    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# TEST SUITE GROUPS - Organize and batch-execute multiple test suites
# ============================================================================

class TestSuiteGroupCreate(BaseModel):
    name: str
    description: Optional[str] = None
    group_type: str = "feature"  # feature, regression, smoke, sprint, release
    priority: int = 5  # 1-10, 1 being highest
    tags: Optional[List[str]] = None
    execution_order: str = "sequential"  # sequential, parallel (parallel for future)
    stop_on_failure: bool = False
    default_target_url: Optional[str] = None
    shared_module_ids: Optional[List[int]] = None  # Modules to run before all suites
    shared_browser_type: Optional[str] = None
    shared_automation_framework: Optional[str] = None
    suite_ids: Optional[List[int]] = None  # Initial suites to add to group

class TestSuiteGroupUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    group_type: Optional[str] = None
    priority: Optional[int] = None
    tags: Optional[List[str]] = None
    execution_order: Optional[str] = None
    stop_on_failure: Optional[bool] = None
    default_target_url: Optional[str] = None
    shared_module_ids: Optional[List[int]] = None
    shared_browser_type: Optional[str] = None
    shared_automation_framework: Optional[str] = None
    is_active: Optional[bool] = None

class TestSuiteGroupResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    group_type: str
    priority: int
    tags: Optional[List[str]]
    execution_order: str
    stop_on_failure: bool
    default_target_url: Optional[str]
    shared_module_ids: Optional[List[int]]
    shared_browser_type: Optional[str]
    shared_automation_framework: Optional[str]
    is_active: bool
    created_by: Optional[str]
    created_at: datetime
    updated_at: Optional[datetime]
    total_suites: int
    last_executed_at: Optional[datetime]
    last_execution_status: Optional[str]
    execution_count: int
    # Include the suites in the group
    suites: Optional[List["TestSuiteBrief"]] = None
    
    model_config = ConfigDict(from_attributes=True)

class TestSuiteBrief(BaseModel):
    """Brief version of TestSuite for listing in groups"""
    id: int
    name: str
    description: Optional[str]
    suite_type: str
    category: str
    usage_count: int
    
    model_config = ConfigDict(from_attributes=True)

class GroupSuiteMembershipAdd(BaseModel):
    """Add suites to a group"""
    suite_ids: List[int]

class GroupSuiteMembershipRemove(BaseModel):
    """Remove suites from a group"""
    suite_ids: List[int]

class GroupExecutionRequest(BaseModel):
    """Request to execute all suites in a group"""
    target_url: str
    browser_type: Optional[str] = None  # Override shared_browser_type
    automation_framework: Optional[str] = None  # Override shared_automation_framework
    stop_on_failure: Optional[bool] = None  # Override group default
    suite_ids_to_run: Optional[List[int]] = None  # Optionally run only specific suites

class GroupExecutionRunResponse(BaseModel):
    id: int
    group_id: int
    target_url: str
    status: str
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    total_suites: int
    passed_suites: int
    failed_suites: int
    skipped_suites: int
    test_run_ids: Optional[List[Dict[str, Any]]]  # [{suite_id, test_run_id, status}]
    browser_type: Optional[str]
    automation_framework: Optional[str]
    stop_on_failure: bool
    created_at: datetime
    triggered_by: Optional[str]
    
    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# UPDATED TEST SUITE SCHEMAS - Add prerequisite support
# ============================================================================

class TestSuiteCreateWithPrereqs(TestSuiteCreate):
    """Extended TestSuiteCreate with prerequisite module support"""
    prerequisite_module_ids: Optional[List[int]] = None  # Modules to run before this suite

class TestSuiteUpdateWithPrereqs(TestSuiteUpdate):
    """Extended TestSuiteUpdate with prerequisite module support"""
    prerequisite_module_ids: Optional[List[int]] = None  # Update prerequisite modules

class TestSuiteResponseWithPrereqs(TestSuiteResponse):
    """Extended TestSuiteResponse with prerequisite module support"""
    prerequisite_module_ids: Optional[List[int]] = None
    prerequisite_modules: Optional[List[TestModuleBrief]] = None  # Full module info

class TestSuiteUsageWithPrereqs(BaseModel):
    """Use test suite with prerequisite parameter overrides"""
    suite_id: int
    target_url: str
    # Parameter overrides for prerequisite modules
    # Format: {module_id: {param_name: value}}
    module_parameter_overrides: Optional[Dict[int, Dict[str, str]]] = None
    # Optionally skip certain prerequisites
    skip_prerequisite_ids: Optional[List[int]] = None