import pytest

from eval.stats import (block_bootstrap, bootstrap_rate, cluster_key, make_blocks, paired_delta,
                        poisson_ci, verdict)


def rows(n, edits, ref=10, seg=None):
    return [{"id": f"u{i}", "char_edits": edits, "char_ref": ref, "ref": f"جملة {i % 3}",
             "meta": {"seg_id": f"{i // 2}_{i}"} if seg else {}} for i in range(n)]


def test_bootstrap_rate_reports_units_and_point_estimate():
    r = bootstrap_rate(rows(20, 2), B=500)
    assert r["estimate"] == pytest.approx(0.2) and r["n_units"] == 20
    assert r["ci95"][0] == pytest.approx(0.2) and r["ci95"][1] == pytest.approx(0.2)   # no variance


def test_cluster_keys_group_casablanca_by_video_and_fleurs_by_sentence():
    rs = rows(6, 1, seg=True)
    r = bootstrap_rate(rs, cluster_key("egy_casablanca"), B=200)
    assert r["n_units"] == 3
    r = bootstrap_rate(rs, cluster_key("msa_fleurs"), B=200)
    assert r["n_units"] == 3
    assert cluster_key("gulf_sada22") is None


def test_casablanca_cluster_without_seg_id_is_an_error():
    with pytest.raises(KeyError):
        bootstrap_rate(rows(4, 1), cluster_key("egy_casablanca"), B=10)


def test_paired_delta_sign_and_mismatch_check():
    a, b = rows(30, 3), rows(30, 1)
    d = paired_delta(a, b, B=500)
    assert d["delta"] == pytest.approx(-0.2) and d["ci95"][1] < 0 and d["p_signflip"] < 0.01
    b[0]["char_ref"] = 99
    with pytest.raises(ValueError):
        paired_delta(a, b, B=10)


def test_poisson_ci_matches_known_values():
    r = poisson_ci(0, 1.0)
    assert r["ci95"][1] == pytest.approx(3.689, abs=0.01) and r["upper95_one_sided"] == pytest.approx(2.996, abs=0.01)
    assert poisson_ci(0, 3.0)["upper95_one_sided"] <= 1.0


def test_verdict_rule():
    assert verdict(0.10, [0.08, 0.12], 0.15) == "met"
    assert verdict(0.20, [0.17, 0.23], 0.15) == "not met"
    assert verdict(0.14, [0.12, 0.17], 0.15) == "inconclusive"


def test_blocks_and_block_bootstrap():
    utts = [{"offset": i * 6.0, "duration": 5.0, "e": 1, "n": 10} for i in range(20)]
    blocks = make_blocks(utts, 30.0)
    assert sum(len(b) for b in blocks) == 20 and len(blocks) >= 3
    lo, hi = block_bootstrap([blocks], lambda us: sum(u["e"] for u in us) / sum(u["n"] for u in us), B=200)
    assert lo == pytest.approx(0.1) and hi == pytest.approx(0.1)
