CREATE TABLE decoded_ticks (
    segment_id bigint NOT NULL,
    tick integer NOT NULL,
    phase text NOT NULL REFERENCES phase_labels,
    PRIMARY KEY (segment_id,tick),
    FOREIGN KEY (segment_id,tick) REFERENCES sensor_ticks
);
CREATE TABLE stroke_windows (
    segment_id bigint NOT NULL,
    start_tick integer NOT NULL,
    end_tick integer NOT NULL,
    recovery_ticks integer NOT NULL CHECK (recovery_ticks >= 0),
    verdict text NOT NULL CHECK (verdict IN ('complete','early_catch','incomplete')),
    PRIMARY KEY (segment_id,start_tick),
    FOREIGN KEY (segment_id,start_tick) REFERENCES decoded_ticks,
    FOREIGN KEY (segment_id,end_tick) REFERENCES decoded_ticks,
    CHECK (start_tick < end_tick)
);
