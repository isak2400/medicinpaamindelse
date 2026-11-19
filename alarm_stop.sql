-- Koeres efter at den gamle testalarm er stoppet og app.py er lukket.
-- Tidligere afsluttede engangspaamindelser forbliver afsluttede.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'reminders'
          AND column_name = 'alarm_finished'
    ) THEN
        ALTER TABLE public.reminders
        ADD COLUMN alarm_finished BOOLEAN NOT NULL DEFAULT FALSE;

        UPDATE public.reminders SET alarm_finished = TRUE WHERE triggered = TRUE;
    END IF;
END $$;
