CREATE TABLE drill_cards (
    segment_id bigint PRIMARY KEY REFERENCES rowing_segments,
    start_tick integer NOT NULL,
    drill text NOT NULL CHECK (drill IN ('recovery_pause','catch_connection')),
    coach_ref text NOT NULL,
    assigned_by bigint NOT NULL REFERENCES users,
    assigned_at timestamptz NOT NULL DEFAULT now(),
    accepted_by bigint REFERENCES users,
    accepted_at timestamptz,
    note text,
    FOREIGN KEY (segment_id,start_tick) REFERENCES stroke_windows,
    CHECK ((accepted_at IS NOT NULL) = (accepted_by IS NOT NULL AND note IS NOT NULL)),
    CHECK (accepted_by IS NULL OR accepted_by <> assigned_by)
);
