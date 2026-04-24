-- Migration: Add URL column to test_steps table
-- Date: 2025-10-17
-- Description: Adds 'url' field to test_steps to support navigation actions

-- Add url column to test_steps table
ALTER TABLE test_steps ADD COLUMN IF NOT EXISTS url VARCHAR;

-- Add comment for documentation
COMMENT ON COLUMN test_steps.url IS 'URL for goto/navigation actions';

