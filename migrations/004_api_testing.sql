-- API Testing Migration
-- Add API testing tables and enable_api_testing column

-- 1. Add enable_api_testing column to test_runs (if it doesn't exist)
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns 
        WHERE table_name='test_runs' AND column_name='enable_api_testing'
    ) THEN
        ALTER TABLE test_runs ADD COLUMN enable_api_testing BOOLEAN DEFAULT FALSE;
    END IF;
END $$;

-- 2. Create api_sessions table (if it doesn't exist)
CREATE TABLE IF NOT EXISTS api_sessions (
    id SERIAL PRIMARY KEY,
    test_run_id INTEGER REFERENCES test_runs(id),
    session_name VARCHAR NOT NULL,
    source_type VARCHAR DEFAULT 'captured',
    environment_data JSONB,
    base_url VARCHAR,
    description TEXT,
    total_requests INTEGER DEFAULT 0,
    successful_requests INTEGER DEFAULT 0,
    failed_requests INTEGER DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE,
    created_by VARCHAR
);

-- 3. Create api_requests table (if it doesn't exist)
CREATE TABLE IF NOT EXISTS api_requests (
    id SERIAL PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES api_sessions(id) ON DELETE CASCADE,
    test_step_id INTEGER REFERENCES test_steps(id),
    request_method VARCHAR NOT NULL,
    request_url VARCHAR NOT NULL,
    request_headers JSONB,
    request_query_params JSONB,
    request_body TEXT,
    request_body_type VARCHAR,
    response_status INTEGER,
    response_status_text VARCHAR,
    response_headers JSONB,
    response_body TEXT,
    response_body_type VARCHAR,
    response_time_ms INTEGER,
    resource_type VARCHAR,
    timestamp TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    request_index INTEGER,
    is_editable BOOLEAN DEFAULT TRUE,
    last_replay_at TIMESTAMP WITH TIME ZONE,
    last_replay_status INTEGER,
    replay_count INTEGER DEFAULT 0
);

-- 4. Create api_performance_results table (if it doesn't exist)
CREATE TABLE IF NOT EXISTS api_performance_results (
    id SERIAL PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES api_sessions(id) ON DELETE CASCADE,
    test_name VARCHAR NOT NULL,
    concurrent_users INTEGER NOT NULL,
    total_requests_config INTEGER,
    duration_seconds_config INTEGER,
    ramp_up_seconds INTEGER,
    think_time_ms INTEGER,
    executed_requests INTEGER NOT NULL,
    successful_requests INTEGER NOT NULL,
    failed_requests INTEGER NOT NULL,
    test_duration_ms INTEGER NOT NULL,
    requests_per_second JSONB,
    avg_response_time_ms JSONB,
    min_response_time_ms INTEGER,
    max_response_time_ms INTEGER,
    median_response_time_ms JSONB,
    p95_response_time_ms JSONB,
    p99_response_time_ms JSONB,
    error_rate_percent JSONB,
    detailed_results JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_by VARCHAR
);

-- 5. Create indexes (if they don't exist)
CREATE INDEX IF NOT EXISTS ix_api_sessions_id ON api_sessions(id);
CREATE INDEX IF NOT EXISTS ix_api_sessions_test_run_id ON api_sessions(test_run_id);
CREATE INDEX IF NOT EXISTS ix_api_sessions_source_type ON api_sessions(source_type);

CREATE INDEX IF NOT EXISTS ix_api_requests_id ON api_requests(id);
CREATE INDEX IF NOT EXISTS ix_api_requests_session_id ON api_requests(session_id);
CREATE INDEX IF NOT EXISTS ix_api_requests_test_step_id ON api_requests(test_step_id);
CREATE INDEX IF NOT EXISTS ix_api_requests_request_method ON api_requests(request_method);
CREATE INDEX IF NOT EXISTS ix_api_requests_response_status ON api_requests(response_status);

CREATE INDEX IF NOT EXISTS ix_api_performance_results_id ON api_performance_results(id);
CREATE INDEX IF NOT EXISTS ix_api_performance_results_session_id ON api_performance_results(session_id);

-- 6. Update alembic version
UPDATE alembic_version SET version_num = '004' WHERE version_num = '003';

-- Confirm
SELECT 'API Testing migration completed successfully!' as message;

