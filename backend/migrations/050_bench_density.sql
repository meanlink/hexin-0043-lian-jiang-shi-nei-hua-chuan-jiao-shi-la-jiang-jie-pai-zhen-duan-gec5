-- 新台架（density=2）每个动作采两遍：tick 与 sample_count 上限放宽，
-- 采样密度在段上显式登记；密度不明的段不允许产生结论。
-- 注：crews.recovery_ticks 存的是旧台架网格基准（2..6），按密度换算在
-- 代码里完成（density.scale_recovery），故该列范围不变。
ALTER TABLE rowing_segments
    ADD COLUMN bench_code text NOT NULL DEFAULT 'LEGACY-1',
    ADD COLUMN sampling_density smallint CHECK (sampling_density IS NULL OR sampling_density IN (1, 2)),
    ADD COLUMN sealed_at timestamptz,
    ADD COLUMN diagnosed_at timestamptz;

ALTER TABLE rowing_segments
    DROP CONSTRAINT rowing_segments_sample_count_check,
    ADD CONSTRAINT rowing_segments_sample_count_check CHECK (sample_count BETWEEN 12 AND 160);

-- sensor_ticks / decoded_ticks / stroke_windows / drill_cards 的 tick 上限
-- 从 79 放宽到 159，以容纳新台架双密度原始时刻。
ALTER TABLE sensor_ticks
    DROP CONSTRAINT sensor_ticks_tick_check,
    ADD CONSTRAINT sensor_ticks_tick_check CHECK (tick BETWEEN 0 AND 159);

ALTER TABLE labelled_cycles
    DROP CONSTRAINT labelled_cycles_tick_check,
    ADD CONSTRAINT labelled_cycles_tick_check CHECK (tick BETWEEN 0 AND 159);

-- decoded_ticks 没有独立 tick check，但其外键引用 sensor_ticks，
-- stroke_windows / drill_cards 通过 (segment_id, start_tick) 外键引用 decoded_ticks，
-- 因此 tick 上限随 sensor_ticks 一并放宽，无需再改约束。

-- 同一异常划程窗口至多一张补练卡：中断恢复/重试后也不会重复开卡。
-- 与 segment_id 主键并存，额外约束“同段同起点窗口”只允许一张卡。
CREATE UNIQUE INDEX drill_cards_segment_window_ux
    ON drill_cards(segment_id, start_tick);

-- 队列批量领取（一次连封 60 段）与 SLA 回查的支撑索引。
CREATE INDEX rowing_segments_state_idx ON rowing_segments(state);
CREATE INDEX rowing_segments_sealed_at_idx
    ON rowing_segments(sealed_at) WHERE sealed_at IS NOT NULL;
