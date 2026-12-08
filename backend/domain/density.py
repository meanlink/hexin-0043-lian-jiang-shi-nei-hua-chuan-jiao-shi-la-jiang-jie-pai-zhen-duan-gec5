"""采样密度适配。

旧台架（density=1）每个动作采一遍，新台架（density=2）每个动作采两遍。
解码前把任意密度的波形降采样回旧台架的标准网格，使同一物理动作在
新旧台架上得到相同长度、相同取值的观测序列，进而得到相同的动作路径
和补练结论。

双密度段含 2N 个 tick（0..2N-1，封段要求无缺号）：偶数 tick 2i 是与
旧台架第 i 拍对齐的主采样，奇数 tick 2i+1 是同一动作内的第二遍采样。
降采样只取偶数 tick 并把 2i 折算为 i，得到与旧台架完全一致的 N 个观测。

密度不明（None）时不得猜测，也不得产生任何与旧台架不同的结论。
"""

from core.errors import DomainError

LEGACY = 1
DOUBLE = 2
SUPPORTED = (LEGACY, DOUBLE)
UNKNOWN_REASON = "sampling_density_unknown"


def require_known(density):
    """密度未登记时只能阻断，绝不带猜测进入解码。"""
    if density is None:
        raise DomainError(409, "Sampling density is not registered for this bench segment")
    if density not in SUPPORTED:
        raise DomainError(409, f"Unsupported sampling density: {density}")
    return density


def standardize(samples, density):
    """把原始波形折算到旧台架网格。

    双密度台架取偶数 tick（与旧台架节拍对齐的主采样），丢弃奇数 tick
    （动作内第二遍），并把 tick 2i 重编号为 i。折算后序列长度减半、
    编号连续，HMM/Viterbi 看到的观测与旧台架逐拍一致。
    """
    require_known(density)
    if density == LEGACY:
        return [dict(row) for row in samples]
    folded = [
        {**row, "tick": row["tick"] // density}
        for row in samples
        if row["tick"] % density == 0
    ]
    return sorted(folded, key=lambda row: row["tick"])


def scale_recovery(group_recovery_ticks, density):
    """旧台架基准回位刻数换算为当前密度原始网格上的刻数。"""
    require_known(density)
    return group_recovery_ticks * density
