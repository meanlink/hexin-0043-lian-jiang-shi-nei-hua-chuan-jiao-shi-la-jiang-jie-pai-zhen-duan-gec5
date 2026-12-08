def inspect(path, required_recovery, density=1):
    """在标准（旧台架）动作路径上按圈划分窗口。

    path 是降采样到旧台架网格后的相位序列。窗口坐标乘回 density，
    使新旧台架对同一物理动作给出相同的 start_tick/end_tick 语义；
    required_recovery 已按 density 换算为原始网格上的回位刻数阈值，
    因此同一短回位在两台架上判定一致（同 short 同卡）。
    """
    starts = [index for index, phase in enumerate(path)
              if phase == "catch" and (index == 0 or path[index - 1] != phase)]
    windows = []
    for offset, start in enumerate(starts):
        stop = starts[offset + 1] - 1 if offset + 1 < len(starts) else len(path) - 1
        if stop <= start:
            continue
        phases = path[start:stop + 1]
        recovery = phases.count("recovery") * density
        if "drive" not in phases or "finish" not in phases or not recovery:
            verdict = "incomplete"
        elif offset + 1 < len(starts) and recovery < required_recovery:
            verdict = "early_catch"
        else:
            verdict = "complete"
        windows.append((start * density, stop * density, recovery, verdict))
    return windows
