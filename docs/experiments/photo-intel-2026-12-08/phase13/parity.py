"""Parity targets copied from the native aggregate rows of R12. No new data."""

GROUPS = ("adult", "G1", "G2", "G3", "G4")
ACQUISITION = {
    "calibration": ((65, 2146),) + ((66, 2178),) * 4,
    "assessment": ((136, 9112),) * 5,
}
TARGETS = {
    "calibration": (
        ((65, 58, 51, 39, 30), (27, 5, 5, 4, 1)),
        ((65, 37, 26, 17, 10), (2, 0, 0, 0, 0)),
    ),
    "assessment": (
        ((136, 113, 108, 90, 53), (98, 37, 31, 22, 9)),
        ((136, 80, 68, 51, 28), (7, 4, 3, 3, 1)),
    ),
}


def check(tag, rows, use):
    n, refs, probes = (34, 33, 407) if tag == "calibration" else (68, 68, 816)
    if (
        use["references"] != refs
        or use["probes"] != probes
        or use["teen_extra"] != refs * 2
        or use["g0_acquired"] != n * 2
    ):
        raise ValueError("acquisition parity")
    if len(rows) != 2:
        raise ValueError("missing cutoff")
    for block, (accepts, errors) in zip(rows, TARGETS[tag]):
        for j, key in enumerate(GROUPS):
            c = block[key]["counts"]
            if (c["valid_g"], c["valid_i"]) != ACQUISITION[tag][j] or c["A"] != [
                accepts[j],
                errors[j],
            ]:
                raise ValueError("native parity")
