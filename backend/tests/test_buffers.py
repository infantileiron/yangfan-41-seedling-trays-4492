import pytest

from src.business.buffers import crop_buffers, quantile_higher


def tray(sample, crop, batch, plants, loss, predicted):
    return dict(sample_id=sample, crop=crop, batch=batch, plants=plants, loss=loss), predicted


def test_quantile_higher_matches_np_higher():
    values = [0.04, 0.01, 0.09, 0.02, 0.05]
    assert quantile_higher(values, 0.9) == 0.09
    assert quantile_higher(values, 0.5) == 0.04
    assert quantile_higher([0.1], 0.9) == 0.1


def test_one_evidence_per_batch_for_same_crop():
    # 同一播种批两个盘的残差必须合并成一份证据，而不是两个分位样本。
    holdout = [
        dict(sample_id="H1", crop="鼠尾草", batch="B-1", plants=50, loss=10),
        dict(sample_id="H2", crop="鼠尾草", batch="B-1", plants=50, loss=4),
        dict(sample_id="H3", crop="鼠尾草", batch="B-2", plants=40, loss=2),
        dict(sample_id="H4", crop="鼠尾草", batch="B-2", plants=60, loss=8),
        dict(sample_id="H5", crop="鼠尾草", batch="B-3", plants=80, loss=1),
        dict(sample_id="H6", crop="鼠尾草", batch="B-3", plants=20, loss=1),
        dict(sample_id="H7", crop="鼠尾草", batch="B-4", plants=40, loss=1),
        dict(sample_id="H8", crop="鼠尾草", batch="B-4", plants=60, loss=1),
        dict(sample_id="H9", crop="鼠尾草", batch="B-5", plants=50, loss=20),
        dict(sample_id="H10", crop="鼠尾草", batch="B-5", plants=50, loss=0),
    ]
    predicted = [8, 2, 2, 4, 1, 1, 1, 1, 5, 5]
    pending = [dict(crop="鼠尾草", plants=100)]
    buffers, manifest = crop_buffers(holdout, predicted, pending)
    entry = manifest["鼠尾草"]
    assert entry["evidence_batches"] == 5
    assert [item["batch"] for item in entry["referenced_batches"]] == ["B-1", "B-2", "B-3", "B-4", "B-5"]
    # B-5 是最严重的一整批：短缺 (20-5)+max(0,0-5)=15，100 株 -> 0.15，90% 分位即该批。
    assert buffers["鼠尾草"] == pytest.approx(0.15)


def test_rare_crop_falls_back_to_pooled_conservative_bound():
    holdout, predicted = [], []
    for index in range(5):
        for crop, loss in (("鼠尾草", 12), ("矮牵牛", 6)):
            holdout.append(dict(sample_id=f"{crop}-{index}", crop=crop, batch=f"B-{index}", plants=60, loss=loss))
            predicted.append(2.0)
    # 稀有苗种只有 2 个留出批。
    holdout += [
        dict(sample_id="rare-1", crop="百日菊", batch="B-0", plants=40, loss=1),
        dict(sample_id="rare-2", crop="百日菊", batch="B-1", plants=40, loss=1),
    ]
    predicted += [0.5, 0.5]
    pending = [dict(crop="百日菊", plants=40), dict(crop="鼠尾草", plants=40)]
    buffers, manifest = crop_buffers(holdout, predicted, pending)
    rare = manifest["百日菊"]
    assert rare["evidence_batches"] == 2
    assert "全局" in rare["buffer_rule"]
    # 回退上界来自全部 12 份整批证据的 90% 分位，不低于稀有苗种自身的小样本分位。
    own_two = quantile_higher([0.0125, 0.0125], 0.9)
    assert buffers["百日菊"] >= own_two
    assert {item["crop"] for item in rare["referenced_batches"]} == {"鼠尾草", "矮牵牛", "百日菊"}
    # 证据充足的苗种仍走自己的分位。
    assert manifest["鼠尾草"]["buffer_rule"] == "苗种留出批 90% 分位"


def test_late_holdout_trays_are_excluded_from_evidence():
    holdout = [
        dict(sample_id="H1", crop="鼠尾草", batch="B-1", plants=50, loss=8),
        dict(sample_id="H2", crop="鼠尾草", batch="B-1", plants=50, loss=None),
    ]
    pending = [dict(crop="鼠尾草", plants=50)]
    buffers, manifest = crop_buffers(holdout, [3.0, 3.0], pending)
    assert manifest["鼠尾草"]["referenced_batches"][0]["plants"] == 50


def test_no_measured_holdout_fails_fast():
    holdout = [dict(sample_id="H1", crop="鼠尾草", batch="B-1", plants=50, loss=None)]
    with pytest.raises(ValueError, match="留出批交回实测"):
        crop_buffers(holdout, [1.0], [dict(crop="鼠尾草", plants=10)])
