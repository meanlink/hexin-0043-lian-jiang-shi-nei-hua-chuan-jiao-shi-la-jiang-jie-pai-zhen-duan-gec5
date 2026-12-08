from random import Random

PHASES = ("approach", "catch", "drive", "finish", "recovery")
VALUES = {"approach": (10, 14), "catch": (52, 13), "drive": (81, 52), "finish": (36, 87), "recovery": (16, 48)}


def labelled_waves():
    rng = Random(202643)
    for index in range(48):
        mode = index % 6
        if mode == 0:
            path = ["approach", "catch", "recovery", "recovery"]
        else:
            path = ["approach", "catch", "drive"] + ["drive"] * (index % 2) + ["finish"]
            path += ["recovery"] * (1 if mode == 1 else (2 + index % 2))
        # The closing fragment makes recovery→approach and approach→catch observable.
        path += ["approach", "catch", "drive", "finish", "recovery", "recovery"]
        for tick, phase in enumerate(path):
            load, slide = VALUES[phase]
            yield f"SIM-REF-{index:02}", tick, phase, load + rng.randint(-4, 4), slide + rng.randint(-4, 4)
