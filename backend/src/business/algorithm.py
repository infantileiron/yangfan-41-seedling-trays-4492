from .forecast import train
from .handoff import allocate


def analyze(rows, parameter, preserved=None):
    if not float(parameter).is_integer():
        raise ValueError("备用苗额度必须是整株数量。")
    pending, predicted, margins, buffer_manifest, metrics = train(rows)
    output, remaining = allocate(pending, predicted, margins, int(parameter), preserved)
    return dict(
        rows=output, remaining=remaining,
        buffers=buffer_manifest,
        summary=f"生成 {len(output)} 盘起苗补给决定。",
        metrics=[dict(label=k, value=round(v, 5) if isinstance(v, float) else v) for k, v in metrics.items()],
        notes=[
            "损耗上界按苗种分别估算，同一播种批只作为一份证据。",
            "稀有苗种留出批不足 5 份时回退全部苗种的整批保守上界。",
            "重算时已签发的盘与株数原样保留，剩余额度按新上界重排。",
        ],
    )
