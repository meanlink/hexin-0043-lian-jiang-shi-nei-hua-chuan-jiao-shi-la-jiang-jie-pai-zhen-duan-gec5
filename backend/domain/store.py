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
