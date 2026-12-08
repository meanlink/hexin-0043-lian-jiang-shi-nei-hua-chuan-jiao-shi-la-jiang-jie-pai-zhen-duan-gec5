import numpy as np

from domain.signals import symbol


def decode(samples, states, initial, transitions, emissions):
    scores = initial + emissions[:, symbol(samples[0])]
    best_previous = []
    for sample in samples[1:]:
        candidates = scores[:, None] + transitions
        previous = np.argmax(candidates, axis=0)
        best_previous.append(previous)
        scores = candidates[previous, np.arange(len(states))] + emissions[:, symbol(sample)]
    current = int(np.argmax(scores))
    score = float(scores[current])
    path = [states[current]]
    for previous in reversed(best_previous):
        current = int(previous[current])
        path.append(states[current])
    return list(reversed(path)), round(score, 8)
