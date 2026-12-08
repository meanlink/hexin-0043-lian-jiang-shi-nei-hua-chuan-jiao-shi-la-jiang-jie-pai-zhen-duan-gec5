def inspect(path, required_recovery):
    starts = [index for index, phase in enumerate(path)
              if phase == "catch" and (index == 0 or path[index - 1] != phase)]
    windows = []
    for offset, start in enumerate(starts):
        stop = starts[offset + 1] - 1 if offset + 1 < len(starts) else len(path) - 1
        if stop <= start:
            continue
        phases = path[start:stop + 1]
        recovery = phases.count("recovery")
        if "drive" not in phases or "finish" not in phases or not recovery:
            verdict = "incomplete"
        elif offset + 1 < len(starts) and recovery < required_recovery:
            verdict = "early_catch"
        else:
            verdict = "complete"
        windows.append((start, stop, recovery, verdict))
    return windows
