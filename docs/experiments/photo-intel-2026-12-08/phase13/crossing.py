"""Paired opposite-slot schedules for three sources of aggregate evidence."""

import numpy as np


def combine(base, extra, present):
    """Distances shaped [probe,group,slot,reference] plus auxiliary slot and type.

    Only opposite-slot auxiliary distances are supplied. Reference availability
    is indexed by reference, original auxiliary slot and type. Missing base
    trials are NaN. Either auxiliary missing triggers joint fallback.
    """
    n, g, k, m = base.shape
    if n != m or g != 5 or k != 2 or extra.shape != base.shape + (2,) or present.shape != (n, 2, 2):
        raise ValueError("schedule")
    if present.dtype != np.bool_ or np.isinf(base).any() or (base < 0).any():
        raise ValueError("invalid base")
    usable = present.all(axis=2)[:, ::-1].T[None, None, :, :]
    valid = usable & np.isfinite(base)
    if not np.isfinite(extra[valid]).all() or (extra[valid] < 0).any():
        raise ValueError("invalid auxiliary")
    means = np.where(valid[..., None], (base[..., None] + extra) * 0.5, base[..., None])
    arms = np.stack((base, means[..., 0], means[..., 1]))
    return arms.reshape(3, n, 2 * g, n)


def schedule(fixed, views):
    """Build scalar contrasts once. Views are [lineage, group, slot, coordinate].

    Group order is adult, G0 through G4. G0 is a reference only. No reference
    outside the opposite slot is used for either extra view.
    """
    n, p = fixed.shape
    if views.shape != (n, 6, 2, p):
        raise ValueError("missing view")
    for block in (fixed, views):
        if not (np.isfinite(block).all(axis=-1) | np.isnan(block).all(axis=-1)).all():
            raise ValueError("partial acquisition")
    present = np.isfinite(views[:, :2]).all(axis=-1).transpose(0, 2, 1)
    refok = np.isfinite(fixed).all(axis=-1)
    base = np.full((n, 5, 2, n), np.nan)
    extra = np.full(base.shape + (2,), np.nan)
    for i in range(n):
        for g, source in enumerate((0, 2, 3, 4, 5)):
            for s in (0, 1):
                z = views[i, source, s]
                if not np.isfinite(z).all():
                    continue
                base[i, g, s] = np.linalg.norm(fixed - z, axis=-1)
                extra[i, g, s] = np.linalg.norm(views[:, :2, 1 - s] - z, axis=-1)
    available = present & refok[:, None, None]
    usable = available.all(axis=2)
    fallback = refok[:, None] & ~usable
    mask = np.isfinite(base) & fallback[:, ::-1].T[None, None, :, :]
    changes = np.diagonal(mask, axis1=0, axis2=3)
    usage = dict(
        g0_acquired=int(present[:, :, 1].sum()),
        references=int(refok.sum()),
        probes=int(np.isfinite(views).all(axis=-1).sum()),
        adult_extra=int(available[:, :, 0].sum()),
        teen_extra=int(available[:, :, 1].sum()),
        both=int(usable.sum()),
        fallback=int(fallback.sum()),
        fallback_positive=int(changes.sum()),
        fallback_negative=int(mask.sum() - changes.sum()),
    )
    return combine(base, extra, present), usage
