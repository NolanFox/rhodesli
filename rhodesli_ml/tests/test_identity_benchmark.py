"""Exposure-separated identity benchmark — synthetic fixtures."""

import numpy as np

from rhodesli_ml.evaluation import identity_benchmark as ib


def unit(v):
    v = np.asarray(v, dtype=np.float32)
    return v / np.linalg.norm(v)


def make_fixture():
    rng = np.random.default_rng(0)
    base = {k: unit(rng.normal(size=16)) for k in ("P", "Q", "R")}
    rows, labels, photos = [], [], []

    def add(person, photo, noise):
        rows.append(unit(base[person] + noise * rng.normal(size=16)))
        labels.append(person)
        photos.append(photo)

    add("P", "ph1", 0.3)
    add("P", "ph2", 0.3)
    add("P", "ph3", 0.3)
    add("Q", "ph1", 0.3)
    add("Q", "ph4", 0.3)
    add("R", "ph5", 0.3)  # single-exposure identity -> open-set probe
    emb = np.stack(rows)
    return emb, np.array(labels, dtype=object), photos


def test_same_photo_rows_share_an_exposure_group():
    emb, labels, photos = make_fixture()
    groups, _ = ib.build_exposure_groups(photos, emb)
    assert groups[0] == groups[3]  # P and Q in ph1
    assert groups[0] != groups[1]


def test_near_duplicate_faces_merge_across_photos():
    emb, labels, photos = make_fixture()
    emb = emb.copy()
    emb[2] = emb[1]  # ph3 is a rescan of ph2
    groups, links = ib.build_exposure_groups(photos, emb)
    assert groups[1] == groups[2] and links


def test_query_never_sees_its_own_exposure_and_misses_are_counted():
    emb, labels, photos = make_fixture()
    emb = emb.copy()
    emb[2] = emb[1]
    groups, _ = ib.build_exposure_groups(photos, emb)
    gallery = np.arange(len(labels))
    queries = ib.eligible_closed_set_queries(labels, groups, gallery)
    bench = ib.Benchmark(emb=emb, labels=labels, groups=groups, gallery_rows=gallery)
    for q in queries:
        r = bench.query(q)
        assert r.true_rank is not None  # counted even when not rank 1
    # row 1's only other P exposure is row 0 (row 2 is its duplicate)
    r1 = bench.query(1)
    assert r1.true_distance == np.linalg.norm(emb[0] - emb[1]).astype(float) or abs(
        r1.true_distance - float(np.linalg.norm(emb[0] - emb[1]))) < 1e-6


def test_open_set_probe_identity_is_removed_from_gallery():
    emb, labels, photos = make_fixture()
    groups, _ = ib.build_exposure_groups(photos, emb)
    gallery = np.arange(len(labels))
    probes = ib.open_set_probes(labels, groups, gallery)
    assert probes == [5]
    bench = ib.Benchmark(emb=emb, labels=labels, groups=groups, gallery_rows=gallery)
    r = bench.query(5, drop_identity="R")
    assert r.true_rank is None and r.best_identity in ("P", "Q")


def test_verification_pairs_exclude_within_exposure_pairs():
    emb, labels, photos = make_fixture()
    groups, _ = ib.build_exposure_groups(photos, emb)
    i, j, gen = ib.verification_pairs(labels, groups, np.arange(len(labels)))
    assert all(groups[a] != groups[b] for a, b in zip(i, j))


def test_metrics_and_bootstrap_shapes():
    res = [ib.QueryResult(0, "P", 1, "P", 0.5, 0.5, 1.0), ib.QueryResult(1, "Q", 2, "P", 0.9, 1.1, 1.1)]
    m = ib.closed_set_metrics(res)
    assert m["rank1"] == 0.5 and m["wrong_tier2"] == 0.5
    lo, hi = ib.cluster_bootstrap(res, ib.rank1, n_boot=50)
    assert 0.0 <= lo <= hi <= 1.0
    d = ib.paired_bootstrap_delta(res, res, ib.rank1, n_boot=20)
    assert d["delta"] == 0.0


def test_tar_at_far_and_auc():
    gen = np.array([0.9, 0.8, 0.7])
    imp = np.linspace(0.0, 0.5, 1000)
    tar, thr = ib.tar_at_far(gen, imp, 1e-2)
    assert tar == 1.0 and thr < 0.7
    assert ib.roc_auc(gen, imp) == 1.0


def test_split_is_stable_and_anonymize_hides_ids():
    assert ib.stable_split("abc") == ib.stable_split("abc")
    assert "abc" not in ib.anonymize("abc")


def test_softmin_between_min_and_mean():
    agg = ib.make_agg_softmin(0.1)
    d = np.array([0.5, 0.9, 1.2])
    assert 0.5 <= agg(d) <= d.mean()


def test_score_transforms_shapes_and_masking():
    emb, labels, photos = make_fixture()
    groups, _ = ib.build_exposure_groups(photos, emb)
    d = ib.distance_matrix(emb)
    assert d.shape == (6, 6) and np.allclose(np.diag(d), 0, atol=1e-3)
    s = ib.snorm_matrix(d, np.arange(6), groups)
    assert s.shape == d.shape and np.isfinite(s).all()
    k = ib.k_reciprocal_matrix(d, groups, k1=3, k2=1, lam=0.3)
    assert k.shape == d.shape and np.isfinite(k).all()


def test_prototype_mode_runs_and_ranks_true_identity():
    emb, labels, photos = make_fixture()
    groups, _ = ib.build_exposure_groups(photos, emb)
    bench = ib.Benchmark(emb=emb, labels=labels, groups=groups, gallery_rows=np.arange(6),
                         prototype=True, weights=np.ones(6))
    assert bench.query(1).true_rank is not None


def test_dir_at_fpir_threshold_from_probes():
    closed = [ib.QueryResult(0, "P", 1, "P", 0.4, 0.4, 1.0), ib.QueryResult(1, "Q", 1, "Q", 0.95, 0.95, 1.0)]
    opened = [ib.QueryResult(9, "R", None, "P", d, None, 2.0) for d in (0.9, 1.0, 1.1, 1.2)]
    out = ib.dir_at_fpir(closed, opened, 0.0)
    assert out["threshold"] == 0.9 and out["dir"] == 0.5 and out["achieved_fpir"] == 0.0


def test_query_vector_substitution_matches_row_query():
    emb, labels, photos = make_fixture()
    groups, _ = ib.build_exposure_groups(photos, emb)
    bench = ib.Benchmark(emb=emb, labels=labels, groups=groups, gallery_rows=np.arange(6))
    a, b = bench.query(1), bench.query(1, vector=emb[1])
    assert (a.true_rank, a.best_identity) == (b.true_rank, b.best_identity)
    assert abs(a.best_distance - b.best_distance) < 1e-6


def test_degradations_are_deterministic_and_shape_preserving():
    from rhodesli_ml.evaluation.degradation import KINDS, degrade

    crop = (np.random.default_rng(1).random((112, 112, 3)) * 255).astype(np.uint8)
    for kind in KINDS:
        out = degrade(crop, kind, seed=3)
        assert out.shape == (112, 112, 3) and out.dtype == np.uint8
        assert np.array_equal(out, degrade(crop, kind, seed=3))


def test_age_gap_holdout_removes_near_age_same_identity_rows():
    labels = np.array(["P", "P", "P", "Q"], dtype=object)
    groups = np.arange(4)
    years = np.array([1920.0, 1925.0, 1960.0, 1921.0])
    ex = ib.age_gap_holdout_exclusions(0, labels, groups, np.arange(4), years, 20)
    assert list(ex) == [1]  # near-age same-person photo removed, far one kept, impostor untouched
    assert ib.age_gap_holdout_exclusions(0, labels, groups, np.arange(4), years, 50) is None
    years[0] = np.nan
    assert ib.age_gap_holdout_exclusions(0, labels, groups, np.arange(4), years, 20) is None


def test_auc_handles_ties():
    assert ib.roc_auc(np.array([0.5, 0.5]), np.array([0.5, 0.5])) == 0.5


def test_age_gap_holdout_is_exposure_level():
    # rows 1 and 2 are one sitting (group 1); row 2 is mis-dated far from the query
    labels = np.array(["P", "P", "P", "P"], dtype=object)
    groups = np.array([0, 1, 1, 2])
    years = np.array([1920.0, 1922.0, 1960.0, 1965.0])
    ex = ib.age_gap_holdout_exclusions(0, labels, groups, np.arange(4), years, 20)
    assert set(ex) == {1, 2}  # the whole near-age sitting is withheld, its mis-dated copy too


def test_withheld_exposure_rows_cover_mates_of_query_and_withheld():
    groups = np.array([0, 0, 1, 1, 2])
    rows = ib.withheld_exposure_rows(groups, 0, np.array([2]))
    assert set(rows) == {1, 2, 3}


def test_safe_output_guard(tmp_path):
    import pytest

    from rhodesli_ml.evaluation.safe_paths import assert_safe_output

    data = tmp_path / "data"
    data.mkdir()
    with pytest.raises(ValueError):
        assert_safe_output(data / "x.json", protected_dirs=[data])
    with pytest.raises(ValueError):
        assert_safe_output(tmp_path / "embeddings.npy")
    with pytest.raises(ValueError):
        assert_safe_output(tmp_path / "in.npz", inputs=[tmp_path / "in.npz"])
    assert assert_safe_output(tmp_path / "ok.json", protected_dirs=[data]).name == "ok.json"


def test_anonymize_is_salted():
    assert ib.anonymize("abc", salt="s1") != ib.anonymize("abc", salt="s2")
