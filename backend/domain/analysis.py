from domain import reference, store, strokes, training, viterbi


def run(conn, segment_id):
    current = store.segment(conn, segment_id, lock=True)
    if current["state"] != "decoding":
        return {"segment_id": segment_id, "state": current["state"], "processed": False}
    group = store.group(conn, current["crew_code"])
    observations = store.samples(conn, segment_id)
    states, cycles = reference.calibration(conn)
    if len(cycles) < 16 or len(states) != 5:
        return block(conn, segment_id, "labelled_waveforms_missing")
    initial, transitions, emissions, digest = training.learn(cycles, states)
    path, score = viterbi.decode(observations, states, initial, transitions, emissions)
    windows = strokes.inspect(path, group["recovery_ticks"])
    if path[0] != "approach" or path[-1] != "recovery" or len(windows) < 2:
        return block(conn, segment_id, "window_lacks_complete_start_or_end_context")
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO decoded_ticks(segment_id,tick,phase) VALUES (%s,%s,%s)",
            [(segment_id, sample["tick"], phase) for sample, phase in zip(observations, path, strict=True)],
        )
        cursor.executemany(
            "INSERT INTO stroke_windows(segment_id,start_tick,end_tick,recovery_ticks,verdict) VALUES (%s,%s,%s,%s,%s)",
            [(segment_id, *window) for window in windows],
        )
    conn.execute(
        "UPDATE rowing_segments SET state='diagnosed',model_digest=%s,model_score=%s WHERE id=%s",
        (digest, score, segment_id),
    )
    return {
        "segment_id": segment_id, "state": "diagnosed", "method": "Discrete HMM + Viterbi", "reference_cycles": len(cycles),
        "model_digest": digest, "log_likelihood": score, "phase_path": path, "verdicts": [row[-1] for row in windows],
    }


def block(conn, segment_id, reason):
    conn.execute(
        "UPDATE rowing_segments SET state='unsupported',block_reason=%s WHERE id=%s", (reason, segment_id),
    )
    return {"segment_id": segment_id, "state": "unsupported", "reason": reason}
