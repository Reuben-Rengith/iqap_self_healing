-- Migration: Add timeout column to test_steps table
-- This supports wait actions that require timeout/duration parameters

-- Add timeout column (INTEGER to store milliseconds)
ALTER TABLE test_steps ADD COLUMN IF NOT EXISTS timeout INTEGER;

-- Optional: Add index if we want to query by timeout
-- CREATE INDEX IF NOT EXISTS idx_test_steps_timeout ON test_steps(timeout);

