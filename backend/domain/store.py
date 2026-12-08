import math

from core.errors import DomainError


def group(conn, code):
    row = conn.execute("SELECT * FROM crews WHERE code=%s", (code,)).fetchone()
    if row is None:
        raise DomainError(404, "Anonymous rowing group not found")
    return row


def segment(conn, segment_id, *, lock=False):
    sql = "SELECT * FROM rowing_segments WHERE id=%s"
    if lock:
        sql += " FOR UPDATE"
    row = conn.execute(sql, (segment_id,)).fetchone()
    if row is None:
        raise DomainError(404, "Synthetic segment not found")
    return row


def samples(conn, segment_id):
    return conn.execute(
        "SELECT tick,load_value,slide_value FROM sensor_ticks WHERE segment_id=%s ORDER BY tick", (segment_id,),
    ).fetchall()


def detail(conn, segment_id):
    row = conn.execute(
        """SELECT s.*,
                  (SELECT count(*) FROM sensor_ticks t WHERE t.segment_id=s.id) AS received_ticks,
                  COALESCE((SELECT jsonb_agg(d.phase ORDER BY d.tick)
                            FROM decoded_ticks d WHERE d.segment_id=s.id),'[]'::jsonb) AS phase_path,
                  COALESCE((SELECT jsonb_agg(to_jsonb(w)-'segment_id' ORDER BY w.start_tick)
                            FROM stroke_windows w WHERE w.segment_id=s.id),'[]'::jsonb) AS strokes,
                  (SELECT to_jsonb(c)-'segment_id' FROM drill_cards c WHERE c.segment_id=s.id) AS drill_card
           FROM rowing_segments s WHERE s.id=%s""", (segment_id,),
    ).fetchone()
    if row is None:
        raise DomainError(404, "Synthetic segment not found")
    return row


def segment_sla(conn, segment_id):
    """单段从封段到出结果的可回查耗时（毫秒）。"""
    row = conn.execute(
        """SELECT id, reference, state, sealed_at, diagnosed_at,
                  EXTRACT(EPOCH FROM (diagnosed_at - sealed_at)) * 1000 AS turnaround_ms
           FROM rowing_segments
           WHERE id=%s AND sealed_at IS NOT NULL AND diagnosed_at IS NOT NULL""",
        (segment_id,),
    ).fetchone()
    if row is None:
        raise DomainError(404, "No sealed-and-resolved segment timing to trace")
    row["turnaround_ms"] = round(row["turnaround_ms"], 3)
    row["within_3000ms"] = row["turnaround_ms"] <= 3000
    return row


def sla_summary(conn, *, limit=60):
    """最近一批已出结果段的回查 SLA：p95 与 3000ms 达标比例。

    覆盖“一次连封 60 段，95% 的段不超过 3000 毫秒”的验收口径。
    """
    rows = conn.execute(
        """SELECT id,
                  EXTRACT(EPOCH FROM (diagnosed_at - sealed_at)) * 1000 AS turnaround_ms
           FROM rowing_segments
           WHERE sealed_at IS NOT NULL AND diagnosed_at IS NOT NULL
           ORDER BY diagnosed_at DESC
           LIMIT %s""",
        (limit,),
    ).fetchall()
    latencies = sorted(row["turnaround_ms"] for row in rows)
    if not latencies:
        return {"segments": 0, "p95_turnaround_ms": None,
                "within_3000ms_pct": None, "target_ms": 3000}
    # 最近秩百分位：p95 是第 ceil(0.95·n) 小的值（0 基索引再减 1），
    # 因此 p95 ≤ 3000 等价于至少 95% 的段达标（n=60 时即至少 57 段）。
    rank = min(len(latencies) - 1, max(0, math.ceil(0.95 * len(latencies)) - 1))
    p95 = round(latencies[rank], 3)
    within = sum(1 for value in latencies if value <= 3000)
    return {
        "segments": len(latencies),
        "p95_turnaround_ms": p95,
        "within_3000ms_pct": round(100.0 * within / len(latencies), 2),
        "target_ms": 3000,
    }
