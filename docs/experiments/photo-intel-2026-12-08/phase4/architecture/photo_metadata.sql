-- PROPOSAL ONLY. Unapplied. Check current types and grants before any migration.
ALTER TABLE public.photos
    ADD COLUMN IF NOT EXISTS caption text,
    ADD COLUMN IF NOT EXISTS back_transcription text,
    ADD COLUMN IF NOT EXISTS back_image text,
    ADD COLUMN IF NOT EXISTS date_taken text,
    ADD COLUMN IF NOT EXISTS date_taken_source text,
    ADD COLUMN IF NOT EXISTS location text,
    ADD COLUMN IF NOT EXISTS occasion text,
    ADD COLUMN IF NOT EXISTS donor text,
    ADD COLUMN IF NOT EXISTS notes text;
