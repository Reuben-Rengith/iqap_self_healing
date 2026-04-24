-- Migration: Add prerequisite_module_ids column to test_modules table
-- This enables modules to have their own prerequisites for module chaining
-- Run this script manually if Alembic migration fails

-- Add the column if it doesn't exist
DO $$ 
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns 
        WHERE table_name = 'test_modules' AND column_name = 'prerequisite_module_ids'
    ) THEN
        ALTER TABLE test_modules ADD COLUMN prerequisite_module_ids JSON;
        RAISE NOTICE 'Added prerequisite_module_ids column to test_modules table';
    ELSE
        RAISE NOTICE 'Column prerequisite_module_ids already exists in test_modules table';
    END IF;
END $$;
