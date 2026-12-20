-- Migration: add new fields to items table
-- Run once against your existing database.
-- Safe to re-run: each statement uses IF NOT EXISTS / DO NOTHING patterns.

ALTER TABLE items ADD COLUMN IF NOT EXISTS status VARCHAR DEFAULT 'active';
ALTER TABLE items ADD COLUMN IF NOT EXISTS manufactured_date VARCHAR;
ALTER TABLE items ADD COLUMN IF NOT EXISTS condition_notes VARCHAR;
ALTER TABLE items ADD COLUMN IF NOT EXISTS borrowed_by_email VARCHAR;
ALTER TABLE items ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP DEFAULT NOW();

-- Migrate existing `retired` boolean → status column (if retired column exists)
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name='items' AND column_name='retired'
    ) THEN
        UPDATE items SET status = 'retired' WHERE retired = TRUE AND status = 'active';
    END IF;
END $$;

-- tag: widen from integer to varchar to support leading-zero strings like "001"
-- Only runs if tag column is still integer type
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name='items' AND column_name='tag'
        AND data_type IN ('integer', 'bigint')
    ) THEN
        ALTER TABLE items ALTER COLUMN tag TYPE VARCHAR USING LPAD(tag::text, 3, '0');
    END IF;
END $$;

-- Migration: add category column to items table
ALTER TABLE items ADD COLUMN IF NOT EXISTS category VARCHAR;

-- Gear-browser reference images and future outdoor booking dates.
ALTER TABLE items ADD COLUMN IF NOT EXISTS image_path VARCHAR;
ALTER TABLE users ADD COLUMN IF NOT EXISTS name VARCHAR;
ALTER TABLE loans ADD COLUMN IF NOT EXISTS door_code VARCHAR;
ALTER TABLE loans ADD COLUMN IF NOT EXISTS locker_codes JSONB;
ALTER TABLE loans ADD COLUMN IF NOT EXISTS start_date TIMESTAMP;
ALTER TABLE gear_groups ADD COLUMN IF NOT EXISTS image_path VARCHAR;
ALTER TABLE gear_groups ADD COLUMN IF NOT EXISTS group_ids JSONB NOT NULL DEFAULT '[]'::jsonb;
UPDATE loans SET status = 'active' WHERE status = 'pending_verification';

-- v3.0: replace is_admin / auto_approve flags with a single role.
-- Existing admins become developers. The old columns are left unused.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name='users' AND column_name='role'
    ) THEN
        ALTER TABLE users ADD COLUMN role VARCHAR NOT NULL DEFAULT 'manual';
        UPDATE users SET role = CASE
            WHEN is_admin THEN 'developer'
            WHEN auto_approve THEN 'auto'
            ELSE 'manual'
        END;
    END IF;
END $$;
UPDATE loans SET locker_codes = NULL, door_code = NULL WHERE status = 'pending_review';

-- v3.0: per-admin email notification choices.
ALTER TABLE users ADD COLUMN IF NOT EXISTS notify_requests BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS notify_overdue BOOLEAN NOT NULL DEFAULT TRUE;

-- v3.0: trip details asked for on outdoor loans.
ALTER TABLE loans ADD COLUMN IF NOT EXISTS trip JSONB;

-- v3.2: admin notes. The app creates this table at startup and fills it with
-- the gear-officer tips only if the table is new, so run this only when you
-- won't start the app against the same database (the tips would be skipped).
CREATE TABLE IF NOT EXISTS notes (
    id SERIAL PRIMARY KEY,
    title VARCHAR NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    authors VARCHAR,
    is_public BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMP,
    updated_by INTEGER REFERENCES users(id)
);

-- v3.3: note authors, and public notes members can read.
ALTER TABLE notes ADD COLUMN IF NOT EXISTS authors VARCHAR;
ALTER TABLE notes ADD COLUMN IF NOT EXISTS is_public BOOLEAN NOT NULL DEFAULT FALSE;
