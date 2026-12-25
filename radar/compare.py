"""Does the v3 shadow score beat the public one? Run on the server: python3 -m radar.compare

v3 was tuned on forecasts made before it was recorded, so only forecasts that carry a frozen "v3" count here.
AUC: chance that a launch which halved within an hour got a higher score than one which did not. 0.5 = coin flip.
"""
import random
from .outcomes import HALVED

MIN_N, MIN_HALVED = 150, 40


def auc(rows, key):
    pos, neg = [r[key] for r in rows if r["halved"]], [r[key] for r in rows if not r["halved"]]
    if not pos or not neg:
        return None
    return sum((a > b) + 0.5 * (a == b) for a in pos for b in neg) / (len(pos) * len(neg))


def compare(st, rounds=1000, seed=1):
    rows = [{"v2": f["score"], "v3": f["v3"], "halved": f["h1"]["change"] <= HALVED}
            for f in st.get("forecasts", {}).values() if f.get("v3") is not None and "h1" in f]
    out = {"n": len(rows), "halved": sum(r["halved"] for r in rows), "v2": auc(rows, "v2"), "v3": auc(rows, "v3")}
    if out["n"] < MIN_N or out["halved"] < MIN_HALVED:
        return {**out, "verdict": "too early"}
    rnd, gain = random.Random(seed), []
    for _ in range(rounds):
        s = rnd.choices(rows, k=len(rows))
        a, b = auc(s, "v2"), auc(s, "v3")
        if a is not None:
            gain.append(b - a)
    gain.sort()
    lo, hi = gain[int(0.025 * len(gain))], gain[int(0.975 * len(gain)) - 1]
    return {**out, "gain_95": (round(lo, 3), round(hi, 3)), "verdict": "v3 is better" if lo > 0 else "v3 is worse" if hi < 0 else "no clear difference"}


if __name__ == "__main__":
    from .loop import load_state
    r = compare(load_state())
    print(f"forecasts: {r['n']} (need {MIN_N}), halved in 1 h: {r['halved']} (need {MIN_HALVED})")
    for k in ("v2", "v3"):
        print(f"{k} AUC: {'-' if r[k] is None else format(r[k], '.3f')}")
    if "gain_95" in r:
        print("v3 minus v2, 95% interval:", *r["gain_95"])
    print("verdict:", r["verdict"])
