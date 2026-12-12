# Holding crop geometry fixed under print damage

**Prospective mechanism test only. Unrun.** New study requiring independent
review, access approval and a fresh sample. No opening or extension of an
existing benchmark. No candidate, tuning, deployment or identity inference.

**One hypothesis.** On synthetic child targets acquired under both conditions,
more than half the net genuine acceptance loss under combined print damage
will remain when damaged pixels are sampled using the exact clean crop geometry.
This would prioritize information loss within the crop over changes in landmark
placement or retry padding. It would not isolate the recognizer from image loss.

## Frozen design

* Use [HDA-SynChildFaces](https://doi.org/10.3389/frsip.2024.1308505),
  M. Falkenberg, A. B. Ottsen, M. Ibsen and C. Rathgeb (2024). Synthetic
  lineages and transformation targets only. Upstream training consent unverified.
  Noncommercial research, no redistribution. No historical material.
* A fresh evaluator alone samples from the same publisher version using the
  original B2-R2 development eligibility and decoding rules. One distinct accepted
  adult reference, adult probes and all five target groups with both original
  slots (0 and 12). Exclude all previously drawn generator seeds, aliases and
  duplicate components via an independent custodian's exclusion ledger. Never
  reopen old tests. Require a complete exclusion audit before proceeding.
* Order eligible lineages by ascending SHA-256 of UTF-8 text formed by
  concatenating the literal `fixed-crop-v1/` and the canonical decimal seed.
  Take the first 256, no replacement. Use the original pre-inference exact
  and near-duplicate checks across distinct capture origins, including comparison
  against prior exclusion fingerprints. Drop every implicated lineage before
  inference. No outcome-based filtering. If the exclusion information, byte
  permission, full draw or exact original operators are unavailable, stop.
* Use only the original **development** combined operator and baseline from
  the frozen B2-R2 release, protocol digest
  `86ed3457a1fd8d086c4a6507071ca3c6e8239ddd9cb70104244ea7172f6d38a4`,
  baseline digest
  `4fb4d593ff8c8f3db381a99052832ae33733cfa2b00a513531ff0a9ca37bfe8b`.
  Require the identical development implementation, including the original
  damage operator from evaluator custody. Require an unchanged pixel grid.
  Derive one noise seed per slot from the first 15 hexadecimal digits of SHA-256
  of UTF-8 `fixed-crop-noise-v1/{seed}/{slot}`, substituting unpadded decimal
  integers, interpreting those digits in base 16. Share it across targets
  and arms. No change to the reference. No new calibration. Accept only unit
  Euclidean distance strictly below 1.2102867584335188. This is a fixed
  development cutoff, with no promise of a particular false match rate.
* The evaluator pins the manifest, environment, operator, model and scorer
  hashes before inference. One offline CPU thread. Use the frozen baseline
  detector at 640 and 0.5, retry only on empty with the original 40% gray
  padding, abstain unless exactly one detection. Keep the five-point alignment,
  112-pixel crop and normalized feature extraction unchanged.
* **C** is clean, **D** is damaged with its own native alignment. **L** uses
  the exact same damaged pixels as D. Copy only the clean probe's geometric
  transform, including its own padding decision, interpolation and boundary
  handling, onto those pixels. Apply damage before any padding. Never use
  reference geometry, replace pixels or rescue a missed detection. Retain
  the damaged image for L even if its own padding decision differed. Apply
  the clean transform in the clean padded coordinate system, with identical
  constant padding if and only if the clean probe needed the retry. Require
  byte-identical clean self-replay through this path, including crop and vector.
  A nonfinite result, replay discrepancy or changed image grid voids inference.
* Keep only whole lineages with the reference and all 12 probes evaluable in
  C and D. L must succeed on that entire support. Report attrition by target
  and condition and native all-scheduled rates counting misses as failures.
  Show the adult control and each target separately, with both slots. Report
  the fraction surviving, counts crossing each way and conditional false match
  rates against all other retained references. No individual output, rankings
  or retained crops, landmarks, vectors or scores. The geometry intervention
  requires a clean counterpart and cannot serve as a field method.

## One decision

Within each complete lineage average the binary genuine acceptances for
each arm over the ten child probes, equal weights. For each lineage compute
`B = C − D` and `T = (C − L) − 0.5 × B`. Average over complete lineages.
Positive T means more than half the net loss remains when geometry is fixed.
The adult arm is descriptive only. Report all three rates, B, C − L, L − D
and T with paired 95% intervals. Do not select subgroups or a second cutoff.

Use 10,000 whole-lineage bootstrap draws with replacement of the original
complete count n, in the frozen hash order. Draw once with
`Generator(PCG64(632091)).integers(0, n, size=(10000, n), dtype=np.int64)`
in NumPy. Use linear 2.5th and 97.5th percentiles of draw means.
Use identical draws across all three arms. One analysis after data lock.

Return **INCONCLUSIVE** if the custody or replay checks fail, more than 5%
of the 256 drawn lineages collide, fewer than 180 are complete, or the lower
95% bound for B is at most 5 percentage points. Otherwise **SUPPORT** if
the lower bound for T exceeds zero, **REJECT** if its upper bound is at
most zero and **INCONCLUSIVE** otherwise. This is a majority-loss diagnostic
on selected synthetic edits. It cannot establish natural aging or performance
on damaged historical photographs.
