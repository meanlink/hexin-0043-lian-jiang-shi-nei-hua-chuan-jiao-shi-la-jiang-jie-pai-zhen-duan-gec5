from itertools import groupby


def calibration(conn):
    phases = [row["key"] for row in conn.execute("SELECT key FROM phase_labels ORDER BY ordinal")]
    rows = conn.execute(
        "SELECT cycle_code,tick,phase,load_value,slide_value FROM labelled_cycles ORDER BY cycle_code,tick",
    ).fetchall()
    cycles = [list(group) for _, group in groupby(rows, key=lambda row: row["cycle_code"])]
    return phases, cycles
