"""新旧台架同动作 → 同路径、同结论（核心等价性，无数据库依赖）。

用真实的 demo 标注波形训练 HMM，再用真实 Viterbi 解码同一物理动作的
旧台架（每动作一遍，N 个 tick）与新台架（每动作两遍，2N 个 tick）波形，
断言降采样后两者的观测、最优相位路径、按圈结论完全一致。

双密度约定：段含 2N 个无缺号 tick（0..2N-1，封段可通过）；偶数 tick 2i
是与旧台架第 i 拍对齐的主采样，奇数 tick 2i+1 是动作内第二遍。降采样
取偶数 tick 并把 2i 折算为 i，得到与旧台架逐拍一致的 N 个观测。
"""
from itertools import groupby

import pytest

from domain import density, strokes, training, viterbi
from domain.demo_waves import PHASES, VALUES, labelled_waves
from domain.signals import symbol


def _trained_model():
    rows = list(labelled_waves())
    cycles = [list(group) for _, group in groupby(rows, key=lambda r: r[0])]
    # labelled_waves 产出 tuple(cycle_code, tick, phase, load, slide)，
    # training.learn 需要 dict 行。
    dict_cycles = [
        [{"phase": p, "load_value": ld, "slide_value": sd} for _, _, p, ld, sd in cyc]
        for cyc in cycles
    ]
    initial, transitions, emissions, digest = training.learn(dict_cycles, list(PHASES))
    return initial, transitions, emissions, digest


def _legacy_obs(path):
    """旧台架：N 个 tick（0..N-1），每拍一个观测。"""
    return [
        {"tick": idx, "load_value": VALUES[phase][0], "slide_value": VALUES[phase][1]}
        for idx, phase in enumerate(path)
    ]


def _double_obs(path):
    """新台架：2N 个无缺号 tick（0..2N-1），每个动作采两遍。

    偶数 tick 2i 取第 i 拍的规范值（与旧台架对齐）；
    奇数 tick 2i+1 取同动作的第二遍（这里用同一相位的规范值模拟）。
    """
    rows = []
    for idx, phase in enumerate(path):
        load, slide = VALUES[phase]
        rows.append({"tick": idx * 2, "load_value": load, "slide_value": slide})
        rows.append({"tick": idx * 2 + 1, "load_value": load, "slide_value": slide})
    return rows


# 含一个短回位窗口（catch 之间只有 1 个 recovery，低于基准 2 刻）。
PHASE_PATH = [
    "approach", "catch", "drive", "finish", "recovery",
    "approach", "catch", "drive", "finish", "recovery",
    "approach", "catch",
]
GROUP_RECOVERY = 2


def test_double_density_folds_to_identical_observations():
    legacy = _legacy_obs(PHASE_PATH)
    expanded = _double_obs(PHASE_PATH)
    assert len(expanded) == 2 * len(legacy)
    # 新台架原始时刻连续无缺号，封段检查可通过。
    assert sorted(r["tick"] for r in expanded) == list(range(2 * len(legacy)))

    folded = density.standardize(expanded, density.DOUBLE)
    # 取偶数 tick 后长度减半，编号重排为 0..N-1，与旧台架逐拍一致。
    assert len(folded) == len(legacy)
    assert [r["tick"] for r in folded] == list(range(len(legacy)))
    assert [symbol(r) for r in folded] == [symbol(r) for r in legacy]


def test_legacy_passes_through_unchanged():
    legacy = _legacy_obs(PHASE_PATH)
    out = density.standardize(legacy, density.LEGACY)
    assert out == legacy


def test_same_path_and_verdict_across_benches():
    initial, transitions, emissions, _ = _trained_model()
    legacy = _legacy_obs(PHASE_PATH)
    folded_double = density.standardize(_double_obs(PHASE_PATH), density.DOUBLE)

    path_legacy, _ = viterbi.decode(legacy, list(PHASES), initial, transitions, emissions)
    path_double, _ = viterbi.decode(folded_double, list(PHASES), initial, transitions, emissions)
    assert path_legacy == path_double == PHASE_PATH

    win_legacy = strokes.inspect(
        path_legacy, density.scale_recovery(GROUP_RECOVERY, density.LEGACY), density.LEGACY)
    win_double = strokes.inspect(
        path_double, density.scale_recovery(GROUP_RECOVERY, density.DOUBLE), density.DOUBLE)

    verdicts_legacy = [w[-1] for w in win_legacy]
    verdicts_double = [w[-1] for w in win_double]
    assert verdicts_legacy == verdicts_double
    # 短回位在两台架上都判 early_catch（旧台架判短，新台架不得判正常）。
    assert "early_catch" in verdicts_legacy
    assert verdicts_double.count("early_catch") == verdicts_legacy.count("early_catch")
    # 窗口在各自原始网格上的物理语义一致：新台架坐标恰好翻倍。
    assert [(s, e) for s, e, _, _ in win_double] == \
           [(s * 2, e * 2) for s, e, _, _ in win_legacy]
    # 回位计数在新台架原始网格上翻倍，但与阈值同比例换算，结论不变。
    assert [r for _, _, r, _ in win_double] == [r * 2 for _, _, r, _ in win_legacy]


def test_threshold_scaling_prevents_divergent_conclusion():
    """文档化缺陷修复：若不按密度换算阈值，短回位会在新台架被误判正常。"""
    short_path = ["catch", "drive", "finish", "recovery", "approach", "catch"]
    # 旧台架：1 刻 recovery < 基准 2 → 短。
    legacy_verdict = strokes.inspect(
        short_path, density.scale_recovery(GROUP_RECOVERY, density.LEGACY), density.LEGACY)[0][-1]
    # 正确实现（阈值换算 + recovery 计数折算）：仍是短。
    fixed = strokes.inspect(
        short_path, density.scale_recovery(GROUP_RECOVERY, density.DOUBLE), density.DOUBLE)[0][-1]
    assert legacy_verdict == fixed == "early_catch"

    # 反例：直接把旧阈值 2 用在双密度原始计数上（recovery=2 不小于 2）→ 误判正常。
    buggy = strokes.inspect(short_path, GROUP_RECOVERY, density.DOUBLE)[0][-1]
    assert buggy == "complete"
    assert buggy != legacy_verdict  # 这正是题目描述的“新台架判正常、漏开卡”。


def test_unknown_density_is_rejected_never_guessed():
    with pytest.raises(Exception):
        density.require_known(None)
    with pytest.raises(Exception):
        density.standardize([{"tick": 0}], None)


def test_odd_ticks_are_the_second_pass_and_get_dropped():
    rows = [
        {"tick": 0, "load_value": 10, "slide_value": 14},  # 主采样
        {"tick": 1, "load_value": 99, "slide_value": 99},  # 第二遍，应被丢弃
        {"tick": 2, "load_value": 52, "slide_value": 13},  # 主采样
        {"tick": 3, "load_value": 88, "slide_value": 88},  # 第二遍，应被丢弃
    ]
    folded = density.standardize(rows, density.DOUBLE)
    assert [r["tick"] for r in folded] == [0, 1]
    assert folded[0]["load_value"] == 10
    assert folded[1]["load_value"] == 52
