from domain import density, reference, store, strokes, training, viterbi


def run(conn, segment_id):
    current = store.segment(conn, segment_id, lock=True)
    if current["state"] != "decoding":
        # 中断恢复后重试同一个已完成的段：直接拒绝重复处理，
        # 同一段只保留一份结论和一张补练卡。
        return {"segment_id": segment_id, "state": current["state"], "processed": False}
    group = store.group(conn, current["crew_code"])
    raw = store.samples(conn, segment_id)
    factor = current["sampling_density"]
    if factor is None:
        # 防御性兜底：正常路径在封段时已拦截，密度不明绝不解码。
        return block(conn, segment_id, density.UNKNOWN_REASON)
    observations = density.standardize(raw, factor)
    states, cycles = reference.calibration(conn)
    if len(cycles) < 16 or len(states) != 5:
        return block(conn, segment_id, "labelled_waveforms_missing")
    initial, transitions, emissions, digest = training.learn(cycles, states)
    path, score = viterbi.decode(observations, states, initial, transitions, emissions)
    required_recovery = density.scale_recovery(group["recovery_ticks"], factor)
    windows = strokes.inspect(path, required_recovery, factor)
    if path[0] != "approach" or path[-1] != "recovery" or len(windows) < 2:
        return block(conn, segment_id, "window_lacks_complete_start_or_end_context")
    # 幂等写入：中断恢复后重跑同一段，先清除上一轮残留再插入，
    # 配合主键/唯一约束保证同一段只有一份解码、窗口和补练卡。
    conn.execute("DELETE FROM drill_cards WHERE segment_id=%s", (segment_id,))
    conn.execute("DELETE FROM stroke_windows WHERE segment_id=%s", (segment_id,))
    conn.execute("DELETE FROM decoded_ticks WHERE segment_id=%s", (segment_id,))
    with conn.cursor() as cursor:
        # 解码相位写回原始网格的规范采样点（标准 tick i → 原始 tick i×density），
        # 这样 decoded_ticks(segment_id,tick) 的外键精确指向偶数主采样，
        # 而不是双密度段里的奇数第二遍采样；density=1 时坐标不变。
        cursor.executemany(
            "INSERT INTO decoded_ticks(segment_id,tick,phase) VALUES (%s,%s,%s)",
            [(segment_id, sample["tick"] * factor, phase)
             for sample, phase in zip(observations, path, strict=True)],
        )
        cursor.executemany(
            "INSERT INTO stroke_windows(segment_id,start_tick,end_tick,recovery_ticks,verdict) "
            "VALUES (%s,%s,%s,%s,%s)",
            [(segment_id, *window) for window in windows],
        )
    conn.execute(
        "UPDATE rowing_segments SET state='diagnosed',model_digest=%s,model_score=%s,"
        "block_reason=NULL,diagnosed_at=now() WHERE id=%s",
        (digest, score, segment_id),
    )
    return {
        "segment_id": segment_id, "state": "diagnosed", "method": "Discrete HMM + Viterbi",
        "reference_cycles": len(cycles), "sampling_density": factor,
        "model_digest": digest, "log_likelihood": score, "phase_path": path,
        "verdicts": [row[-1] for row in windows],
    }


def block(conn, segment_id, reason):
    conn.execute(
        "UPDATE rowing_segments SET state='unsupported',block_reason=%s,diagnosed_at=now() "
        "WHERE id=%s", (reason, segment_id),
    )
    return {"segment_id": segment_id, "state": "unsupported", "reason": reason}
