"""封段→结果 SLA 计算（p95 与 3000ms 达标率），无数据库依赖。"""
from domain import store


class _Conn:
    def __init__(self, rows):
        self._rows = rows

    def execute(self, _sql, _params=()):
        class _R:
            def fetchall(self_inner):
                return list(self._rows)
        return _R()


def _rows(values):
    return [{"id": i, "turnaround_ms": float(v)} for i, v in enumerate(values)]


def test_empty_returns_nulls():
    out = store.sla_summary(_Conn([]))
    assert out["segments"] == 0 and out["p95_turnaround_ms"] is None
    assert out["within_3000ms_pct"] is None and out["target_ms"] == 3000


def test_60_segments_95pct_meets_3000ms():
    # 边界：57 段达标 + 3 段超标。第 ceil(.95*60)=57 小值仍达标（=1000），
    # 因此 p95 ≤ 3000，达标率恰好 95%。
    values = [1000] * 57 + [5000, 6000, 7000]
    out = store.sla_summary(_Conn(_rows(values)), limit=60)
    assert out["segments"] == 60
    assert out["within_3000ms_pct"] == 95.0
    assert out["p95_turnaround_ms"] == 1000.0
    assert out["p95_turnaround_ms"] <= 3000


def test_60_segments_breach_is_detected():
    # 仅 56 段达标（93.33%），第 57 小值是第一个超标段 → p95=5000，SLA 不达标。
    values = [1000] * 56 + [5000, 6000, 7000, 8000]
    out = store.sla_summary(_Conn(_rows(values)), limit=60)
    assert out["within_3000ms_pct"] == 93.33
    assert out["p95_turnaround_ms"] == 5000.0
    assert out["p95_turnaround_ms"] > 3000


def test_60_segments_all_fast_passes():
    values = [250, 800, 1200, 2999] * 15
    out = store.sla_summary(_Conn(_rows(values)), limit=60)
    assert out["segments"] == 60
    assert out["within_3000ms_pct"] == 100.0
    assert out["p95_turnaround_ms"] <= 3000


def test_small_batch_rank_never_negative_or_oob():
    out = store.sla_summary(_Conn(_rows([100, 200])), limit=60)
    # ceil(.95*2)=2 → 索引 1，取最大值 200。
    assert out["p95_turnaround_ms"] == 200.0
    assert out["within_3000ms_pct"] == 100.0
