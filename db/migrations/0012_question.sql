-- ask-meeting: one question about one transcript run; the answer (with located quotes) is stored as written
CREATE TABLE question (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    recording_id uuid NOT NULL REFERENCES recording (id) ON DELETE CASCADE,
    stt_run_id   uuid NOT NULL REFERENCES stt_run (id) ON DELETE CASCADE,
    model_id     text NOT NULL,
    text         text NOT NULL,
    answer       jsonb,
    status       text NOT NULL DEFAULT 'queued'
                 CHECK (status IN ('queued', 'running', 'done', 'failed', 'cancelled')),
    error        text,
    wall_ms      integer,
    tokens_in    integer,
    tokens_out   integer,
    created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX question_recording_idx ON question (recording_id, created_at);
