from core.errors import DomainError
from core.jobs import enqueue
from domain import store
from domain.contracts import SegmentIn, TicksIn


def open_segment(conn, body: SegmentIn, actor):
    store.group(conn, body.crew_code)
    return conn.execute(
        "INSERT INTO rowing_segments(reference,crew_code,sample_count,submitted_by) "
        "VALUES (%s,%s,%s,%s) RETURNING *", (body.reference, body.crew_code, body.sample_count, actor),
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
    job = enqueue(conn, "decode_synthetic_rowing", {"segment_id": segment["id"]})
    conn.execute(
        "UPDATE rowing_segments SET state='decoding',job_id=%s WHERE id=%s", (job["id"], segment["id"]),
    )
    return {"segment_id": segment["id"], "state": "decoding", "job_id": job["id"]}
