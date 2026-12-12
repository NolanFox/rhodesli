"""Score P5-DEDUP reader labels against the private key (frozen rule in PROTOCOL.md)."""
import json
import math
import sys
from pathlib import Path


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(c - h, 3), round(c + h, 3))


def kappa(x, y):
    n = len(x)
    po = sum(a == b for a, b in zip(x, y)) / n
    px, py = sum(x) / n, sum(y) / n
    pe = px * py + (1 - px) * (1 - py)
    return round((po - pe) / (1 - pe), 3) if pe < 1 else 1.0


def main(d):
    d = Path(d)
    key = {k["id"]: k for k in json.load(open(d / "sheets_key.json"))}
    A = {r["id"]: r["label"] for r in json.load(open(d / "reader_sonnet.json"))}
    B = {r["id"]: r["label"] for r in json.load(open(d / "reader_opus.json"))}
    assert set(A) == set(B) == set(key), "reader files must cover all 80 ids"
    summ = json.load(open(d / "run1" / "summary.json"))
    out = {}
    for g in ("cand", "hard", "rand"):
        ids = [i for i in key if key[i]["group"] == g]
        cons = [i for i in ids if A[i] == B[i] == "SAME_PRINT"]
        out[g] = dict(n=len(ids), consensus_same_print=len(cons),
                      disagree=sum(1 for i in ids if (A[i] == "SAME_PRINT") != (B[i] == "SAME_PRINT")),
                      labels_sonnet={l: sum(1 for i in ids if A[i] == l) for l in ("SAME_PRINT", "SAME_SITTING", "DIFFERENT", "UNSURE")},
                      labels_opus={l: sum(1 for i in ids if B[i] == l) for l in ("SAME_PRINT", "SAME_SITTING", "DIFFERENT", "UNSURE")})
    c = out["cand"]
    prec = c["consensus_same_print"] / c["n"]
    lo, hi = wilson(c["consensus_same_print"], c["n"])
    # M1 precision on the reviewed candidates it also flags
    m1_ids = [i for i in key if key[i]["group"] == "cand" and key[i].get("m1")]
    m1_pos = sum(1 for i in m1_ids if A[i] == B[i] == "SAME_PRINT")
    allids = sorted(key)
    k = kappa([A[i] == "SAME_PRINT" for i in allids], [B[i] == "SAME_PRINT" for i in allids])
    total_flags = summ["m2_flags_beyond_b0"]
    est = dict(point=round(prec * total_flags, 1), low=round(lo * total_flags, 1), high=round(hi * total_flags, 1))
    syn = summ["synthetic"]
    rule = dict(
        precision_lower_ge_080=lo >= 0.80 and c["n"] >= 15,
        ge3_missed_by_b0=c["consensus_same_print"] >= 3,
        synthetic_recall_ge_090=syn["m2"] / syn["n"] >= 0.90,
        zero_control_fp=summ["control_m2_flags"] == 0,
        no_random_control_same_print=out["rand"]["consensus_same_print"] == 0,
    )
    res = dict(groups=out, m2_precision=round(prec, 3), m2_precision_wilson95=[lo, hi],
               m1_on_reviewed=dict(n=len(m1_ids), consensus_same_print=m1_pos),
               kappa_same_print=k, est_same_print_pairs_missed_by_b0_in_archive=est,
               synthetic=dict(n=syn["n"], b0=syn["b0"], m1=syn["m1"], m2=syn["m2"],
                              m2_recall=round(syn["m2"] / syn["n"], 3), m2_recall_wilson95=wilson(syn["m2"], syn["n"]),
                              m1_recall=round(syn["m1"] / syn["n"], 3)),
               controls_3000=dict(m1_flags=summ["control_m1_flags"], m2_flags=summ["control_m2_flags"]),
               rule=rule, verdict="ADOPT" if all(rule.values()) else "REJECT")
    (d / "scored.json").write_text(json.dumps(res, indent=2))
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main(sys.argv[1])
