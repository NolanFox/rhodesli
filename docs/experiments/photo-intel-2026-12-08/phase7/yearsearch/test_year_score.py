"""Synthetic judgments only. No packet, source files or readers required."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest


def local(name):
    spec = importlib.util.spec_from_file_location("yearsearch_" + name, Path(__file__).with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Other experiments also have a packet.py. Scope this dependency to this test module.
with pytest.MonkeyPatch.context() as patch:
    patch.syspath_prepend(str(Path(__file__).parent))
    patch.setitem(sys.modules, "packet", local("packet"))
    score = local("score")

READ = ("READ", "FORM", "1901")
UNSURE = ("UNSURE", None, None)


def example():
    blocks = []
    for i, (n, unique) in enumerate(zip([34, 3, 5, 2, 1, 1], [20, 3, 3, 1, 1, 1])):
        g = [f"g{i}-{j}" for j in range(n)]
        b = [f"b{i}-{j}" for j in range(unique)] + g[unique:]
        blocks.append(dict(gemini=g, blind=b, layout=list(g)))
    # Six layout-only cases separate the secondary and primary denominators.
    blocks[0]["layout"][:9] = [f"l{j}" for j in range(6)] + blocks[0]["blind"][:3]
    study = sorted({k for block in blocks for arm in block.values() for k in arm})
    target = [f"t{i}" for i in range(31)]
    lists = dict(blocks=blocks, target=target, target_blind=target[:16], target_layout=target[15:])
    index = {k: dict(field="nonblank" if k.startswith("g") else "no_record",
                     years=[READ[2]] if k.startswith("g") else []) for k in study + target}
    key = [dict(id=k, key=k, group="study" if k in study else "target") for k in index]
    key += [dict(id=f"r{i}", key=f"g0-{i}", group="repeat") for i in range(4)]
    key += [dict(id=f"c{i}", group="blank" if i < 3 else "serial") for i in range(6)]
    assert len(key) == 122
    return lists, index, key


def sample(which):
    lists, index, key = example()
    votes = {r["id"]: READ if "key" in r and which(r["key"]) else score.NONE for r in key}
    return lists, index, key, votes, votes.copy()


def test_paired_overlap_bounds_and_literal_agreement():
    inputs = sample(lambda k: k.startswith("g"))
    results = score.assess(*inputs)
    primary = results["comparisons"]["blind"]
    assert results["decision"] == "ADOPT"
    assert results["union"]["n"] == 81 and results["arms"]["gemini"]["literal_hits"] == 46
    assert primary["shared_positive"] == 17 and primary["delta_count"] == 29
    assert primary["without_largest"] == 9/12 and primary["winning_blocks"] == 6
    assert primary["bounds"] == [29/46]*2
    assert results["paired95"]["gemini"] == [1, 1]
    assert results["paired95"] == score.assess(*inputs)["paired95"]
    assert results["comparisons"]["layout"]["delta_count"] == 9
    assert READ[2] not in json.dumps(results) and "g0-1" not in json.dumps(results)


def test_gain_and_replication_are_both_required():
    first_four = {f"g0-{i}" for i in range(4)}
    for keys, expected in [(first_four, "INCONCLUSIVE"), (first_four | {"g0-4"}, "REJECT"),
                           (first_four | {"g1-0"}, "ADOPT"), (first_four | {"g0-21"}, "REJECT")]:
        assert score.assess(*sample(keys.__contains__))["decision"] == expected
    assert score.assess(*sample(lambda k: True))["decision"] == "REJECT"


def test_target_and_layout_only_hits_cannot_rescue_primary():
    results = score.assess(*sample(lambda k: k.startswith(("t", "l"))))
    assert results["decision"] == "INCONCLUSIVE"
    assert results["target_union"]["positive"] == 31
    for arm in results["target"].values():
        assert arm["kinds"] == {"FORM": 16}
        assert arm["exact95"] == pytest.approx([.025**(1/16), 1])
    assert score.exact(0, 16) == pytest.approx([0, 1-.025**(1/16)])
    assert score.exact(8, 16) == pytest.approx([.24651011, .75348989])


def test_disagreements_unsure_and_secondary_literal_match():
    inputs = sample(lambda k: k.startswith("g"))
    a, b = inputs[-2:]
    b["g0-6"] = ("READ", "CAPTION", READ[2])
    b["g0-7"] = ("READ", "FORM", "1902")
    a["g0-8"] = b["g0-8"] = ("READ", "FORM", "1903")
    a["b0-1"] = b["b0-1"] = UNSURE
    a["g0-21"] = UNSURE  # shared uncertainty cancels in the paired bounds
    results = score.assess(*inputs)
    assert results["arms"]["gemini"]["positive"] == 43
    assert results["arms"]["gemini"]["literal_hits"] == 42
    assert results["arms"]["gemini"]["conflicts"] == 3
    assert results["arms"]["blind"]["abstentions"] == [2, 1]
    assert results["comparisons"]["blind"]["bounds"] == [26/46, 29/46]


@pytest.mark.parametrize("bad", [["c0"], ["c4"], ["r0", "r3"]])
def test_one_reader_can_fail_controls(bad):
    inputs = sample(lambda k: k.startswith("g"))
    for k in bad:
        inputs[-1][k] = READ if k.startswith("c") else UNSURE
    assert score.assess(*inputs)["decision"] == "INCONCLUSIVE"


def test_strict_responses(tmp_path):
    key = [dict(id=k) for k in "xy"]
    a = dict(id="x", status="READ", year=READ[2], kind="FORM")
    b = dict(id="y", status="NONE", year=None, kind=None)
    assert score.responses([a, b], key) == dict(x=READ, y=score.NONE)
    for rows in ([a], [a, a], [b, a], [a, b, b], [dict(a, text=""), b], [dict(a, year=1901), b],
                 [dict(a, year="2100"), b], [dict(a, kind="OTHER"), b], [a, dict(b, kind="FORM")]):
        with pytest.raises(ValueError):
            score.responses(rows, key)
    path = tmp_path / "votes"
    path.write_text('[{"id":"x","id":"y"}]')
    with pytest.raises(ValueError, match="Duplicate"):
        score.reader_file(path)
    with pytest.raises(ValueError, match="Repeated"):
        score.run(tmp_path, path, path, tmp_path)


def test_replaced_source_rejected(tmp_path):
    source = tmp_path / "example"
    source.write_bytes(b"test")
    index = {"x": dict(name=source.name, sha=score.digest(source))}
    score.verify_sources(index, tmp_path)
    source.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Changed"):
        score.verify_sources(index, tmp_path)
