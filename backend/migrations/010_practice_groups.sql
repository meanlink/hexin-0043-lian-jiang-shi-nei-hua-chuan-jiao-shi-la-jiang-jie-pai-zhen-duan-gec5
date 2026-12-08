CREATE TABLE crews (
    code text PRIMARY KEY,
    drill text NOT NULL,
    recovery_ticks integer NOT NULL CHECK (recovery_ticks BETWEEN 2 AND 6)
);
CREATE TABLE phase_labels (
    key text PRIMARY KEY CHECK (key IN ('approach','catch','drive','finish','recovery')),
    ordinal smallint NOT NULL UNIQUE CHECK (ordinal BETWEEN 1 AND 5)
);
CREATE TABLE labelled_cycles (
    cycle_code text NOT NULL,
    tick integer NOT NULL CHECK (tick BETWEEN 0 AND 79),
    phase text NOT NULL REFERENCES phase_labels,
    load_value integer NOT NULL CHECK (load_value BETWEEN 0 AND 120),
    slide_value integer NOT NULL CHECK (slide_value BETWEEN 0 AND 100),
    PRIMARY KEY (cycle_code,tick)
);
