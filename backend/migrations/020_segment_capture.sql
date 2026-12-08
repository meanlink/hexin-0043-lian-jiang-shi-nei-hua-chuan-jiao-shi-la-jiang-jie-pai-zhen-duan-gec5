CREATE TABLE rowing_segments (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reference text NOT NULL UNIQUE,
    crew_code text NOT NULL REFERENCES crews,
    sample_count integer NOT NULL CHECK (sample_count BETWEEN 12 AND 80),
    submitted_by bigint NOT NULL REFERENCES users,
    job_id bigint UNIQUE REFERENCES jobs,
    state text NOT NULL DEFAULT 'open' CHECK (state IN ('open','decoding','diagnosed','unsupported','assigned','accepted')),
    model_digest text,
    model_score double precision,
    block_reason text,
    CHECK ((state = 'unsupported') = (block_reason IS NOT NULL))
);
CREATE TABLE sensor_ticks (
    segment_id bigint NOT NULL REFERENCES rowing_segments,
    tick integer NOT NULL CHECK (tick BETWEEN 0 AND 79),
    load_value integer NOT NULL CHECK (load_value BETWEEN 0 AND 120),
    slide_value integer NOT NULL CHECK (slide_value BETWEEN 0 AND 100),
    PRIMARY KEY (segment_id,tick)
);
