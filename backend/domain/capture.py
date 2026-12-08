from core.errors import DomainError
from core.jobs import enqueue
from domain import density, store
from domain.contracts import DensityIn, SegmentIn, TicksIn


def open_segment(conn, body: SegmentIn, actor):
    store.group(conn, body.crew_code)
    return conn.execute(
        "INSERT INTO rowing_segments(reference,crew_code,sample_count,bench_code,sampling_density,submitted_by) "
        "VALUES (%s,%s,%s,%s,%s,%s) RETURNING *",
        (body.reference, body.crew_code, body.sample_count, body.bench_code, body.sampling_density, actor),
    ).fetchone()


def append(conn, segment, body: TicksIn):
    if segment["state"] != "open":
        raise DomainError(409, "A sealed segment retains its original waveform")
    if any(row.tick >= segment["sample_count"] for row in body.samples):
        raise DomainError(409, "A tick lies outside the declared exercise window")
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO sensor_ticks(segment_id,tick,load_value,slide_value) VALUES (%s,%s,%s,%s)",
            [(segment["id"], row.tick, row.load_value, row.slide_value) for row in body.samples],
        )
    return {"segment_id": segment["id"], "recorded": len(body.samples)}


def seal(conn, segment):
    if segment["state"] != "open":
        raise DomainError(409, "Only an open segment can be sealed")
    actual = {row["tick"] for row in store.samples(conn, segment["id"])}
    missing = sorted(set(range(segment["sample_count"])) - actual)
    if missing:
        raise DomainError(409, f"Segment has missing sensor ticks: {', '.join(map(str,missing))}")
    conn.execute(
        "UPDATE rowing_segments SET sealed_at=now() WHERE id=%s", (segment["id"],),
    )
    # 密度不明：不进入解码队列，直接阻断，绝不产生与旧台架不同的结论。
    if segment["sampling_density"] is None:
        conn.execute(
            "UPDATE rowing_segments SET state='unsupported',block_reason=%s WHERE id=%s",
            (density.UNKNOWN_REASON, segment["id"]),
        )
        return {
            "segment_id": segment["id"], "state": "unsupported",
            "reason": density.UNKNOWN_REASON, "job_id": None,
        }
    job = enqueue(conn, "decode_synthetic_rowing", {"segment_id": segment["id"]})
    conn.execute(
        "UPDATE rowing_segments SET state='decoding',job_id=%s WHERE id=%s", (job["id"], segment["id"]),
    )
    return {"segment_id": segment["id"], "state": "decoding", "job_id": job["id"]}


def retry_decoding(conn, segment):
    """中断恢复：worker 崩溃后段仍停在 decoding，用原段重新入队。

    不新建段、不清波形；analysis.run 的状态守卫与幂等写入保证
    最终只落一份结论和一张补练卡。
    """
    if segment["state"] != "decoding":
        raise DomainError(409, "Only a segment interrupted while decoding can be retried")
    if segment["sampling_density"] is None:
        raise DomainError(409, "Density must be registered before retrying")
    job = enqueue(conn, "decode_synthetic_rowing", {"segment_id": segment["id"]})
    conn.execute(
        "UPDATE rowing_segments SET job_id=%s WHERE id=%s", (job["id"], segment["id"]),
    )
    return {"segment_id": segment["id"], "state": "decoding", "job_id": job["id"], "retried": True}


def register_density(conn, segment, body: DensityIn):
    """补登记采样密度后从原段重试：复用原 segment id，结论与卡不重复。"""
    if segment["state"] != "unsupported" or segment["block_reason"] != density.UNKNOWN_REASON:
        raise DomainError(409, "Density backfill applies only to a segment blocked for unknown density")
    if segment["sample_count"] % body.sampling_density:
        raise DomainError(409, "sample_count must divide evenly by the sampling density")
    job = enqueue(conn, "decode_synthetic_rowing", {"segment_id": segment["id"]})
    conn.execute(
        "UPDATE rowing_segments SET sampling_density=%s,block_reason=NULL,state='decoding',job_id=%s "
        "WHERE id=%s",
        (body.sampling_density, job["id"], segment["id"]),
    )
    return {"segment_id": segment["id"], "state": "decoding", "job_id": job["id"],
            "sampling_density": body.sampling_density}
