"""段状态机的内存集成测试（无需 Postgres/Redis）。

用一个最小的假连接在内存里承载 rowing_segments / sensor_ticks /
stroke_windows / drill_cards / jobs，并 patch 掉只与数据库交互的
store、jobs、reference，驱动真实的 capture / analysis / lessons 状态机，
覆盖：密度不明阻断、补登记后原段重试、解码幂等、同段单卡。
"""
import pytest

from core.errors import DomainError
from domain import analysis, capture, density, lessons
from domain.contracts import CardIn, DensityIn, SegmentIn, SampleIn, TicksIn


class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return self._rows


class FakeCursor:
    def __init__(self, db):
        self.db = db

    def executemany(self, _sql, seq):
        for row in seq:
            if isinstance(row, dict):
                self.db.sensor_ticks.append(dict(row))
            else:  # sensor_ticks 元组：(segment_id, tick, load_value, slide_value)
                seg_id, tick, load_value, slide_value = row
                self.db.sensor_ticks.append(
                    {"segment_id": seg_id, "tick": tick,
                     "load_value": load_value, "slide_value": slide_value})

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeConn:
    def __init__(self, db):
        self.db = db

    def cursor(self):
        return FakeCursor(self.db)

    def execute(self, sql, params=()):
        sql = " ".join(sql.split())
        p = list(params)
        # 仅实现状态机实际用到的语句模式。
        if sql.startswith("SELECT * FROM rowing_segments WHERE id=%s FOR UPDATE") or \
           sql.startswith("SELECT * FROM rowing_segments WHERE id=%s"):
            seg = next((s for s in self.db.segments if s["id"] == p[0]), None)
            return FakeResult([dict(seg)] if seg else [])
        if sql.startswith("INSERT INTO rowing_segments"):
            new = {
                "id": self.db.next_seg, "reference": p[0], "crew_code": p[1],
                "sample_count": p[2], "bench_code": p[3], "sampling_density": p[4],
                "submitted_by": p[5], "state": "open", "job_id": None,
                "block_reason": None, "sealed_at": None, "diagnosed_at": None,
                "model_digest": None, "model_score": None,
            }
            self.db.next_seg += 1
            self.db.segments.append(new)
            return FakeResult([dict(new)])
        if sql.startswith("INSERT INTO jobs"):
            job = {"id": self.db.next_job, "kind": p[0], "status": "queued",
                   "payload": p[1], "result": None, "error": None}
            self.db.next_job += 1
            self.db.jobs.append(job)
            return FakeResult([{"id": job["id"], "kind": job["kind"], "status": "queued"}])
        if sql.startswith("UPDATE rowing_segments SET state='unsupported'"):
            seg = self._seg(p[-1])
            seg["state"] = "unsupported"
            seg["block_reason"] = p[0]
            return FakeResult([])
        if "sealed_at=now()" in sql and "state='decoding'" not in sql:
            seg = self._seg(p[0]); seg["sealed_at"] = "TS"
            return FakeResult([])
        # 补登记密度的更新必须先于通用 decoding 分支匹配（两者都含 state='decoding'）。
        if sql.startswith("UPDATE rowing_segments SET sampling_density=%s"):
            seg = self._seg(p[2])
            seg["sampling_density"] = p[0]; seg["block_reason"] = None
            seg["state"] = "decoding"; seg["job_id"] = p[1]
            return FakeResult([])
        if "state='decoding',job_id" in sql or sql.startswith("UPDATE rowing_segments SET state='decoding'"):
            seg = self._seg(p[-1]); seg["state"] = "decoding"; seg["job_id"] = p[0]
            return FakeResult([])
        if sql.startswith("UPDATE rowing_segments SET job_id=%s"):
            seg = self._seg(p[1]); seg["job_id"] = p[0]
            return FakeResult([])
        if "state='diagnosed'" in sql:
            seg = self._seg(p[2])
            seg.update(state="diagnosed", model_digest=p[0], model_score=p[1],
                       block_reason=None, diagnosed_at="TS2")
            return FakeResult([])
        if sql.startswith("DELETE FROM drill_cards"):
            self.db.cards[:] = [c for c in self.db.cards if c["segment_id"] != p[0]]
            return FakeResult([])
        if sql.startswith("DELETE FROM stroke_windows"):
            self.db.windows[:] = [w for w in self.db.windows if w["segment_id"] != p[0]]
            return FakeResult([])
        if sql.startswith("DELETE FROM decoded_ticks"):
            self.db.decoded[:] = [d for d in self.db.decoded if d["segment_id"] != p[0]]
            return FakeResult([])
        if sql.startswith("INSERT INTO decoded_ticks"):
            self.db.decoded.extend({"segment_id": a, "tick": b, "phase": c} for a, b, c in self.db._pending)
            self.db._pending.clear()
            return FakeResult([])
        if sql.startswith("INSERT INTO stroke_windows"):
            self.db.windows.extend(
                {"segment_id": a, "start_tick": b, "end_tick": c,
                 "recovery_ticks": d, "verdict": e} for a, b, c, d, e in self.db._pending_win)
            self.db._pending_win.clear()
            return FakeResult([])
        if sql.startswith("INSERT INTO drill_cards"):
            self.db.cards.append(
                {"segment_id": p[0], "start_tick": p[1], "drill": p[2],
                 "coach_ref": p[3], "assigned_by": p[4]})
            return FakeResult([])
        if sql.startswith("UPDATE rowing_segments SET state='assigned'"):
            self._seg(p[0])["state"] = "assigned"
            return FakeResult([])
        if sql.startswith("SELECT verdict FROM stroke_windows"):
            win = next((w for w in self.db.windows
                        if w["segment_id"] == p[0] and w["start_tick"] == p[1]), None)
            return FakeResult([{"verdict": win["verdict"]}] if win else [])
        if sql.startswith("SELECT 1 FROM drill_cards"):
            hit = next((c for c in self.db.cards
                        if c["segment_id"] == p[0] and c["start_tick"] == p[1]), None)
            return FakeResult([{"?": 1}] if hit else [])
        raise AssertionError(f"unhandled SQL: {sql}")

    def _seg(self, sid):
        return next(s for s in self.db.segments if s["id"] == sid)


class FakeDB:
    def __init__(self):
        self.segments, self.sensor_ticks, self.jobs = [], [], []
        self.windows, self.decoded, self.cards = [], [], []
        self._pending, self._pending_win = [], []
        self.next_seg, self.next_job = 1, 100


@pytest.fixture
def patched(monkeypatch):
    db = FakeDB()
    conn = FakeConn(db)

    monkeypatch.setattr(capture.store, "group", lambda c, code: {"code": code, "recovery_ticks": 2})
    monkeypatch.setattr(capture.store, "samples",
                        lambda c, sid: [dict(t) for t in db.sensor_ticks if t["segment_id"] == sid])
    monkeypatch.setattr(capture, "enqueue",
                        lambda c, kind, payload: conn.execute(
                            "INSERT INTO jobs (kind,payload) VALUES (%s,%s)", (kind, payload)).fetchone())
    monkeypatch.setattr(analysis.store, "segment",
                        lambda c, sid, lock=False: next(
                            (dict(s) for s in db.segments if s["id"] == sid), None))
    monkeypatch.setattr(analysis.store, "group", lambda c, code: {"code": code, "recovery_ticks": 2})
    monkeypatch.setattr(analysis.store, "samples",
                        lambda c, sid: [dict(t) for t in db.sensor_ticks if t["segment_id"] == sid])
    monkeypatch.setattr(analysis.reference, "calibration",
                        lambda c: (["approach", "catch", "drive", "finish", "recovery"],
                                   [object()] * 16))  # 16+ 圈即通过门槛

    # 两个完整划程窗口（各含 drive/finish/recovery），第一个回位不足 → 短回位。
    fixed_path = ["approach", "catch", "drive", "finish", "recovery",
                  "approach", "catch", "drive", "finish", "recovery",
                  "approach", "recovery"]
    fixed_windows = [(1, 4, 1, "early_catch"), (6, 11, 2, "complete")]

    def fake_learn(_cycles, _states):
        return "i", "t", "e", "digest-1"

    def fake_decode(obs, states, *_a):
        # 假解码只要求观测长度符合降采样预期；返回完整、起止上下文齐全的路径。
        assert len(obs) == 12  # 12 旧 tick 或 24 双密度 tick 都折算为 12 个标准观测
        return list(fixed_path), -1.23

    def fake_inspect(_path, required, factor=1):
        return [(s * factor, e * factor, r * factor, v) for s, e, r, v in fixed_windows]

    monkeypatch.setattr(analysis.training, "learn", fake_learn)
    monkeypatch.setattr(analysis.viterbi, "decode", fake_decode)
    monkeypatch.setattr(analysis.strokes, "inspect", fake_inspect)
    monkeypatch.setattr(lessons.store, "detail",
                        lambda c, sid: dict(next(s for s in db.segments if s["id"] == sid)))

    # 让内存假连接承接 analysis 内部 executemany 的批量插入。
    orig_executemany = FakeCursor.executemany

    def routing_executemany(self, sql, seq):
        if sql.startswith("INSERT INTO decoded_ticks"):
            db._pending = list(seq); conn.execute(sql, ())
        elif sql.startswith("INSERT INTO stroke_windows"):
            db._pending_win = list(seq); conn.execute(sql, ())
        else:
            orig_executemany(self, sql, seq)

    monkeypatch.setattr(FakeCursor, "executemany", routing_executemany)
    return db, conn


def _ticks(n):
    return TicksIn(samples=[SampleIn(tick=i, load_value=50, slide_value=50) for i in range(n)])


def test_unknown_density_blocks_without_conclusion(patched):
    db, conn = patched
    seg = capture.open_segment(conn, SegmentIn(reference="SEG-U", crew_code="GROUP-PINE",
                                               sample_count=12), actor=7)
    assert seg["sampling_density"] is None
    capture.append(conn, _seg(conn, seg["id"]), _ticks(12))
    out = capture.seal(conn, _seg(conn, seg["id"]))
    assert out["state"] == "unsupported" and out["reason"] == density.UNKNOWN_REASON
    # 没有任何解码作业、结论或卡。
    assert db.jobs == [] and db.windows == [] and db.cards == []
    assert _seg(conn, seg["id"])["block_reason"] == density.UNKNOWN_REASON


def test_backfill_then_retry_produces_single_conclusion_and_card(patched):
    db, conn = patched
    seg = capture.open_segment(conn, SegmentIn(reference="SEG-B", crew_code="GROUP-PINE",
                                               sample_count=12), actor=7)
    capture.append(conn, _seg(conn, seg["id"]), _ticks(12))
    capture.seal(conn, _seg(conn, seg["id"]))

    # 补登记密度 → 原段回到 decoding，且复用同一个 segment id（不新建）。
    back = capture.register_density(conn, _seg(conn, seg["id"]), DensityIn(sampling_density=1))
    assert back["state"] == "decoding" and back["segment_id"] == seg["id"]
    assert len(db.segments) == 1
    assert db.jobs[-1]["payload"] == {"segment_id": seg["id"]}

    # 首次解码。
    r1 = analysis.run(conn, seg["id"])
    assert r1["state"] == "diagnosed" and len(r1["verdicts"]) == 2
    n_win, n_dec = len(db.windows), len(db.decoded)
    assert n_win == 2 and n_dec == 12

    # 中断恢复后重跑同一段：状态守卫拒绝重复处理（仍是 diagnosed）。
    r2 = analysis.run(conn, seg["id"])
    assert r2.get("processed") is False
    assert len(db.windows) == n_win and len(db.decoded) == n_dec  # 无重复

    # 同一异常窗口开卡，再重复开卡必须被唯一约束/域校验拒绝。
    card = CardIn(start_tick=1, coach_ref="COACH-X")
    lessons.assign(conn, _seg(conn, seg["id"]), card, actor=7)
    assert len(db.cards) == 1 and db.cards[0]["drill"] == "recovery_pause"
    with pytest.raises(DomainError):
        lessons.assign(conn, _seg(conn, seg["id"]), CardIn(start_tick=1, coach_ref="COACH-Y"), actor=7)
    assert len(db.cards) == 1  # 同段同窗口始终一张卡


def test_double_density_folds_before_decode(patched):
    db, conn = patched
    seg = capture.open_segment(conn, SegmentIn(reference="SEG-D", crew_code="GROUP-PINE",
                                               sample_count=24, bench_code="BENCH-NEW",
                                               sampling_density=2), actor=7)
    capture.append(conn, _seg(conn, seg["id"]), _ticks(24))
    out = capture.seal(conn, _seg(conn, seg["id"]))
    assert out["state"] == "decoding"
    result = analysis.run(conn, seg["id"])
    assert result["state"] == "diagnosed" and result["sampling_density"] == 2
    # 24 个原始 tick 降采样为 12 个标准观测，解码路径长度为 12。
    assert len(db.decoded) == 12
    # 解码相位写回原始网格的偶数主采样 tick（0,2,…,22），外键精确对齐。
    decoded_ticks = sorted(d["tick"] for d in db.decoded)
    assert decoded_ticks == list(range(0, 24, 2))
    # 窗口坐标按双密度映射回原始网格（标准 start=1/end=4 → 原始 2/8）。
    assert db.windows[0]["start_tick"] == 2 and db.windows[0]["end_tick"] == 8
    assert db.windows[0]["verdict"] == "early_catch"
    # 回位计数按密度翻倍：标准 1 刻 → 双密度原始网格 2 刻。
    assert db.windows[0]["recovery_ticks"] == 2


def test_retry_only_allowed_while_decoding(patched):
    db, conn = patched
    seg = capture.open_segment(conn, SegmentIn(reference="SEG-R", crew_code="GROUP-PINE",
                                               sample_count=12, sampling_density=1), actor=7)
    with pytest.raises(DomainError):
        capture.retry_decoding(conn, _seg(conn, seg["id"]))  # open 态不可重试
    capture.append(conn, _seg(conn, seg["id"]), _ticks(12))
    capture.seal(conn, _seg(conn, seg["id"]))  # → decoding
    jobs_before = len(db.jobs)
    out = capture.retry_decoding(conn, _seg(conn, seg["id"]))
    assert out["retried"] is True and len(db.jobs) == jobs_before + 1


def _seg(conn, sid):
    return conn.execute("SELECT * FROM rowing_segments WHERE id=%s", (sid,)).fetchone()
