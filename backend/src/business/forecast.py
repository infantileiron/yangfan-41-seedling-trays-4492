from math import ceil

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

from .buffers import crop_buffers
from .trays import matrix, measured, split_trays


def train(rows):
    source, holdout, pending = split_trays(rows)
    src_total = np.array([row["plants"] for row in source])
    src_loss = np.array([row["loss"] for row in source])
    model = HistGradientBoostingRegressor(max_iter=110, max_leaf_nodes=11, min_samples_leaf=13,
                                         learning_rate=.09, l2_regularization=.2, random_state=411129)
    model.fit(matrix(source), src_loss / src_total, sample_weight=src_total)

    def predict(trays):
        return np.clip(model.predict(matrix(trays)), 0, 1) * np.array([row["plants"] for row in trays])

    holdout_predicted = predict(holdout)
    evaluated = measured(holdout)
    evaluated_predicted = np.array([
        value for row, value in zip(holdout, holdout_predicted) if row["loss"] is not None
    ])
    observed = np.array([row["loss"] for row in evaluated])
    residuals = observed - evaluated_predicted
    baseline = (src_loss.sum() / src_total.sum()) * np.array([row["plants"] for row in evaluated])

    pending_predicted = predict(pending)
    buffers, manifest = crop_buffers(holdout, holdout_predicted, pending)
    # 每盘缓冲株数 = 苗种上界率按本盘株数折算后向上取整，保证整株、保守。
    margins = [ceil(buffers[row["crop"]] * int(row["plants"])) for row in pending]
    return pending, pending_predicted, margins, manifest, {
        "盲测损耗数量 MAE": float(np.abs(residuals).mean()),
        "按总率的盲测 MAE": float(np.abs(observed - baseline).mean()),
        "实测留出批数": len({row["batch"] for row in evaluated}),
        "待补齐留出盘数": len(holdout) - len(evaluated),
    }
