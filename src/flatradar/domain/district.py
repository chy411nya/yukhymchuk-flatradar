def normalize_district(d):
    res = d.strip().lower()
    if res == "":
        return None
    return res
