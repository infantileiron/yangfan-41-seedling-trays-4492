# 葶芽苗圃·育苗穴盘起苗损耗预估

分苗种交接预计补苗数量和备用池额度不足的穴盘，复核后签发实际补苗。

葶芽苗圃起苗组 · 11 人，每周把土球完整的幼苗移到周转盆。育苗工记录托盘穴深、基质含水、根团紧实度和脱盘保温时长。起苗组原按相同损耗预配补苗，总量看似够而高风险穴盘常短苗。

- 湿度变化对松散根团影响明显，线性外推偏差大。
- 不同播种批不能作为同一份留出，坏批不能被平均掉。
- 各苗种曾共用一个损耗缓冲，碰上坏批容易少配；稀有苗种留出批少也需要保守上界。
- 仅按总数备苗无法决定哪种规格先用备用盘。

**上游** 穴盘号、作物、播种批分区、待起苗数、基质湿度、根团紧实度与历史实测损耗。

**下游** 分苗种交接预计补苗数量和备用池额度不足的穴盘，复核后签发实际补苗。

## 业务接口

| 模块 | 接口 |
|---|---|
| 穴盘起苗表 | `GET /api/datasets` 查询，`POST /api/datasets` 按内容哈希登记 CSV |
| 损耗估算任务 | `POST /api/runs` 提交异步计算（可带 `shift_id` 班次与 `prior_run_id` 重算来源），`GET /api/runs/{id}` 读取状态、结果和指标 |
| 按盘补苗预测 | `GET /api/domain/transplant-reserves/{run_id}` 提供下游结构化数据，`GET /api/runs/{id}/csv` 导出明细 |
| 按苗种备苗单 | `POST /api/runs/{id}/review` 复核签发，`GET /api/runs/{id}/handoff.csv` 导出已签发项目 |
| 审计 | `GET /api/audit` 读取导入、计算、签发、退回记录 |

## 模型与输入

**直方图梯度提升计数均值与按苗种保守上界的补苗配额**

以训练穴盘的每苗损耗率为目标，在样本权重使用穴盘苗数，采用 HistGradientBoostingRegressor。留出批按整批汇总正向短缺，**同一播种批只算一份证据**，比较预测损耗数 MAE 与按总体历史损耗率的基线。

损耗上界按苗种分别估算：取该苗种整批短缺率的 90% 分位作为每株上界（证据仅 5 批时正好是短缺最严重的一整批），折算到每盘并向上取整为整株缓冲。苗种自身留出批不足 5 份时回退全部苗种的整批保守上界，备苗单 `buffers` 字段写明上界规则和参考了哪些播种批。按实际预计缺苗比例排序，从备用池以整株分配，缺额列待补。

| CSV 字段 | 含义 | 格式 |
|---|---|---|
| `sample_id` | 记录编号 | text |
| `split` | 用途 | 训练 / 留出 / 待处理 |
| `batch` | 播种批号 | text |
| `crop` | 苗种 | 鼠尾草 / 矮牵牛 / 百日菊 |
| `plants` | 待起株数 | 8–128 |
| `depth` | 孔穴深度 mm | 10–100 |
| `moisture` | 基质相对湿度 | 0–100 |
| `root` | 根团紧实度 | 0–1 |
| `minutes` | 移出保温时长 min | 0–120 |
| `loss` | 实测损耗株数 | 0–128 · 可空 |

留出实测允许迟到：留空的留出盘暂不纳入上界证据，待补齐后以新数据版本重新提交计算。运行参数 `reserve` 默认 24，范围 1–150，是**本班备用池共享额度**；同一 `shift_id` 的计算单必须使用相同额度。按待补比例顺序分配，未覆盖部分送班长补排。

### 迟到实测与重算保留

1. 当班先用含空留出记录的数据提交计算并签发部分盘。
2. 迟到的留出实测补齐后，导入完整数据版本，提交新计算单时在 `prior_run_id` 传入来源单，并使用相同 `shift_id`。
3. 重算结果中来源单已签发的盘标记为 `已签发保留`，盘号与株数原样锁定；剩余苗按新上界在剩余额度内重排。若新数据缺少已签发盘或保留株数超出额度，提交即被拒绝。

### 同班并发签发

签发以 `shift_id` 为锁键串行化：所有计算单合起来的发出株数不得超过该班备用池额度，同一盘号不允许在不同单重复计数（重算保留盘除外，按最大株数去重）。备苗单接口返回 `shift_quota`、`shift_issued`、`shift_remaining` 和逐盘台账 `issued_trays`。

数据不足或输入口径不成立时，任务返回 `failed` 及诊断信息。演示使用固定种子；可用数据版本 SHA-256、运行参数与依赖版本复现。

## 启动

```bash
cp .env.example .env
docker compose up -d --build --wait
curl -fsS http://127.0.0.1:19530/healthz
```

API `http://127.0.0.1:19530`，OpenAPI 入口 `/docs`，数据库端口 `18030`（loopback）。
网关、FastAPI、计算 worker、PostgreSQL 16、Redis 均由 Compose 管理。SQLAlchemy 负责持久化，scikit-learn/NumPy 与 SciPy 用于计算。

默认演示账号的邮箱为 `analyst@demo.local`、`reviewer@demo.local` 和 `viewer@demo.local`，统一密码 `Yangfan-demo-2026`。

| 角色 | 权限 |
|---|---|
| 分析员 `analyst` | 导入 CSV、提交计算、读取结果与导出 |
| 复核员 `reviewer` | 检查业务结果、签发或退回复核 |
| 观察员 `viewer` | 读取数据、计算、交接与审计 |

```bash
curl -fsS http://127.0.0.1:19530/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"analyst@demo.local","password":"Yangfan-demo-2026"}'
```

携带返回的 `token`，以 `Authorization: Bearer <token>` 访问业务接口。

## 演示班次

种子数据含两个数据版本：`葶芽苗圃_transplant-reserves_2026-11-29.csv`（一个留出批实测迟到）与同名 `_补齐版.csv`（迟到记录补齐），均可从数据版本接口导出。

1. 06:45 交出当班 CSV 与昨日损耗，其中一个留出批的实测尚未交回。
2. 06:55 区分播种训练批、已实测盲测批与今晨待起盘。
3. 07:05 输入 24 株本班备用苗。
4. 07:07 查看留出 MAE、各苗种上界率与参考批清单（证据不足的苗种走全局保守上界）。
5. 07:15 核对高损耗盘和未覆盖苗数，先签发可确定的盘。
6. 07:20 迟到留出实测补齐，导入 `_补齐版` 并以 `prior_run_id` 重算，已签发盘与株数保留。
7. 07:25 剩余苗按新上界重排后完成签发；同班并发签发受同一备用池额度约束。

## 维护

- 在容器内重播 seed，执行 `docker compose exec -T backend python -m scripts.seed_demo`。同内容只登记一次。
- 本地开发可安装 `backend/requirements.txt`，进入 `backend/` 后为 API 与 worker 设置相同的数据库和 Redis 连接，再分别运行 `uvicorn src.main:app` 和 `python -m src.worker`。
- `backend/src/business` 存放数据生成、核心算法和业务交接，`models/routes/services` 管理存储、认证、任务和复核，`scripts/seed_demo.py` 与 `migrations` 负责初始化。
- `BACKEND_PORT`、`DB_PORT` 控制本机端口，`SEED_DEMO` 控制启动演示数据，`DB_PASSWORD` 和 `JWT_SECRET` 配置连接与签名。部署时使用独立签名密钥及数据库密码，并关闭演示数据。
- `Role`、`Stage`、`Decision` 位于 `src/constants/workflow.py`，用于 JWT、运行响应和复核接口。
- 停止本项目用 `docker compose down`，保留数据库与计算产物命名卷。

本项目采用 MIT 许可，详见 LICENSE。
