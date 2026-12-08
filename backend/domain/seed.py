from domain.demo_waves import PHASES, labelled_waves


def seed(conn):
    conn.execute(
        "INSERT INTO crews(code,drill,recovery_ticks) VALUES ('GROUP-PINE','室内划桨回位课',2),"
        "('GROUP-ASH','分段回位课',3) ON CONFLICT (code) DO NOTHING",
    )
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO phase_labels(key,ordinal) VALUES (%s,%s) ON CONFLICT (key) DO NOTHING",
            [(phase, number) for number, phase in enumerate(PHASES, 1)],
        )
        cursor.executemany(
            "INSERT INTO labelled_cycles(cycle_code,tick,phase,load_value,slide_value) VALUES (%s,%s,%s,%s,%s) "
            "ON CONFLICT (cycle_code,tick) DO NOTHING", labelled_waves(),
        )
