from core.errors import DomainError
from domain import store
from domain.contracts import CardIn

FAULTS = {"early_catch": "recovery_pause", "incomplete": "catch_connection"}


def assign(conn, segment, body: CardIn, actor):
    if segment["state"] != "diagnosed":
        raise DomainError(409, "A fully captured and diagnosed segment is required")
    window = conn.execute(
        "SELECT verdict FROM stroke_windows WHERE segment_id=%s AND start_tick=%s", (segment["id"], body.start_tick),
    ).fetchone()
    kind = FAULTS.get(window["verdict"]) if window else None
    if kind is None:
        raise DomainError(409, "A complete stroke does not warrant a corrective drill")
    # 中断恢复或重试后，同一异常窗口只允许一张补练卡。
    existing = conn.execute(
        "SELECT 1 FROM drill_cards WHERE segment_id=%s AND start_tick=%s",
        (segment["id"], body.start_tick),
    ).fetchone()
    if existing is not None:
        raise DomainError(409, "A drill card already exists for this stroke window")
    conn.execute(
        "INSERT INTO drill_cards(segment_id,start_tick,drill,coach_ref,assigned_by) VALUES (%s,%s,%s,%s,%s)",
        (segment["id"], body.start_tick, kind, body.coach_ref, actor),
    )
    conn.execute("UPDATE rowing_segments SET state='assigned' WHERE id=%s", (segment["id"],))
    return store.detail(conn, segment["id"])


def accept(conn, segment, note, actor):
    if segment["state"] != "assigned":
        raise DomainError(409, "Only an assigned lesson card can be acknowledged")
    card = conn.execute("SELECT assigned_by FROM drill_cards WHERE segment_id=%s", (segment["id"],)).fetchone()
    if card["assigned_by"] == actor:
        raise DomainError(409, "A different coaching account must acknowledge the card")
    conn.execute(
        "UPDATE drill_cards SET accepted_by=%s,accepted_at=now(),note=%s WHERE segment_id=%s",
        (actor, note, segment["id"]),
    )
    conn.execute("UPDATE rowing_segments SET state='accepted' WHERE id=%s", (segment["id"],))
    return store.detail(conn, segment["id"])
