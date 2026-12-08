SYMBOLS = ("front_free", "front_loaded", "mid_loaded", "rear_loaded", "rear_free", "mid_free")


def symbol(row):
    load, slide = row["load_value"], row["slide_value"]
    if slide < 22:
        return 0 if load < 28 else 1
    if slide > 76:
        return 3 if load >= 28 else 4
    return 2 if load >= 40 else 5
