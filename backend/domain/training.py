from hashlib import sha256
import json

import numpy as np

from domain.signals import SYMBOLS, symbol


def normalize(counts):
    return np.log(counts / counts.sum(axis=-1, keepdims=True))


def learn(labeled_sequences, states):
    state_index = {state: index for index, state in enumerate(states)}
    prior = np.full(len(states), 0.10)
    transitions = np.full((len(states), len(states)), 0.10)
    emissions = np.full((len(states), len(SYMBOLS)), 0.20)
    for sequence in labeled_sequences:
        previous = None
        for row in sequence:
            current = state_index[row["phase"]]
            if previous is None:
                prior[current] += 1
            else:
                transitions[previous, current] += 1
            emissions[current, symbol(row)] += 1
            previous = current
    digest = sha256(json.dumps(labeled_sequences, sort_keys=True).encode()).hexdigest()
    return normalize(prior), normalize(transitions), normalize(emissions), digest
