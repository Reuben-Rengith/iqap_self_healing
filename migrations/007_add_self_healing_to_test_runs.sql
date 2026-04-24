-- Migration: Add self-healing settings to test_runs table

DO $$
BEGIN
    -- Add enable_self_healing column
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns 
        WHERE table_name='test_runs' AND column_name='enable_self_healing'
    ) THEN
        ALTER TABLE test_runs 
        ADD COLUMN enable_self_healing BOOLEAN DEFAULT FALSE;
        RAISE NOTICE 'Added enable_self_healing column';
    END IF;

    -- Add self_healing_config_id column
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns 
        WHERE table_name='test_runs' AND column_name='self_healing_config_id'
    ) THEN
        ALTER TABLE test_runs 
        ADD COLUMN self_healing_config_id INTEGER;
        RAISE NOTICE 'Added self_healing_config_id column';
    END IF;

    -- Add foreign key constraint
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.table_constraints 
        WHERE constraint_name='fk_test_runs_self_healing_config'
    ) THEN
        ALTER TABLE test_runs 
        ADD CONSTRAINT fk_test_runs_self_healing_config 
        FOREIGN KEY (self_healing_config_id) 
        REFERENCES self_healing_configs(id) 
        ON DELETE SET NULL;
        RAISE NOTICE 'Added foreign key constraint';
    END IF;

    -- Create index
    IF NOT EXISTS (
        SELECT 1 FROM pg_indexes 
        WHERE indexname='idx_test_runs_self_healing_config_id'
    ) THEN
        CREATE INDEX idx_test_runs_self_healing_config_id 
        ON test_runs(self_healing_config_id);
        RAISE NOTICE 'Created index';
    END IF;
END $$;

