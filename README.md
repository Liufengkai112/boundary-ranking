# 时序异常标注边界对检测器排名的影响

> **Where an anomaly label ends changes which detector wins.** Exact decisions on pairwise AUROC under *all* admissible label boundaries, with reproducible flipping instances validated on Apache Spark run traces.
> 同一次 Spark 故障既可在诱因消失时结束，也可在应用恢复后结束。本研究保持检测分数与点级 AUROC 固定，只改变每个事件的标注终点：利用两模型在共同有效观测上的中秩差，精确判断原赢家在全部允许标注下是否仍然领先，并返回能让两个模型共同复分的窗口。Paper: [`paper/boundary-ranking.pdf`](paper/boundary-ranking.pdf)（8 页中文稿，可编辑稿见同目录 DOCX）.

**一句话**：同一对分数、同一个事件，只把一次执行器故障的标注终点延后 **50 秒**（10 个 5 秒格），两个检测器的 AUROC 差就从 **−0.0298 变成 +0.1094**，赢家互换——而这份反例在两套“已记录口径”下都看不到。

![图 3：每个点为一条合格确认轨迹，两轴异号表示切换口径后换了赢家](figures/observed.png)

研究方案预先指定模型、应用划分及边界规则；计算与文稿由 AI 助手依据该方案完成。

## 主结果

留出应用（4–10）的 23 条受扰轨迹中，19 条满足主分析条件。比较两个检测器：最高节点 CPU 忙碌率的即时值 A，与它的因果平滑值 B（半衰期 20 秒）。

| 比较方式 | 回答的问题 | 19 条合格确认轨迹 |
|---|---|---|
| 切换整条轨迹的记录口径（根因终点 ↔ 延续终点） | 直接采用两种已记录口径会不会换赢家 | **6 条**翻转 |
| 允许每个事件在有记录依据的范围内任取终点 | 整个结束范围内能否换赢家 | **12 条**始终严格领先 · **7 条**可严格翻转 · 0 条只能打平 |
| 固定时长并移动事件，每端最多 80 秒 | 端点至少移动多远才能推翻排名 | **9 条**可翻转 |

- **两套口径都漏掉的反例**（轨迹 `5_5_1000000_91`）：根因口径 A−B = −0.02975，完整延续口径 −0.09025，各事件独立二选一也始终由 B 领先。仅把第 2 个执行器故障的终点延后 10 格，阳性格由 3 增至 13，A−B = **+0.10943**。该轨迹在全部允许标注上的真实差值范围为 [−0.15730, +0.14306]。
- **带幅度的稳定结论**：轨迹 `4_1_100000_61` 的 A−B 在全部允许终点下都落在 [−0.02408, −0.01031]，因此可以说“B 领先至少 0.0103”。
- **外部复核**：在 NAB 归档的 21 条规则采样序列上，对 windowedGaussian 与 numenta 的已发布分数做同样的双端压力测试，7 条可在 16 个观测步内严格翻转。
- **换指标也会换结论**：同一批 19 条轨迹上，PATE 在两份记录口径之间有 5 条翻转，与 AUROC 的 6 条重合 4 条。

## 复现

需要 64 位 Python 3.12；主实验只依赖 NumPy 与 pandas。

```bash
python -m venv .venv-main
# Windows:      .venv-main\Scripts\activate
# Linux/macOS:  source .venv-main/bin/activate
python -m pip install -r requirements-main.txt

python verify_small.py      # 仅标准库：独立枚举器核对 1,482 组「名义位串 × 半径」
python rank_audit.py        # 仅标准库：重现论文的九格手算示例
python verify_results.py    # 复核包内全部见证：386 份 Exathlon + 7 份 NAB，另有 150 组带缺口判向
python check_claims.py      # 从结果表重新统计论文的主要计数
python demo.py --trace 5_5_1000000_91 --family envelope   # 在同一分数、同一掩码上现场复分上面的反例
python replay.py --directory replay-output --jobs 4        # 在空目录从头重算主实验与 NAB，逐字段比对 7 张表
```

`replay.py` 输出 `PASS` 并在目标目录生成 `replay-report.json`、完整结果与日志；`--directory` 须为新目录或空目录。它会把程序与紧凑输入复制到目标目录再重算，不改动仓库内文件——请勿在仓库根目录直接运行 `audit.py`、`summarize.py`、`nab.py`、`pate_run.py`，它们会原地覆盖 `results/`。

PATE 复分需要独立的 Python 3.11 环境（PATE 0.1.1 的依赖与主环境不兼容）：

```bash
py -3.11 -m venv .venv-pate                 # Linux/macOS: python3.11 -m venv .venv-pate
.venv-pate\Scripts\python.exe -m pip install -r requirements-pate.txt
.venv-main\Scripts\python.exe replay.py --directory replay-output --pate-python .venv-pate\Scripts\python.exe
```

验证环境：Python 3.12、NumPy 2.3.5、pandas 3.0.1。在此环境下 `verify_small.py` 输出 1,482，`replay.py` 输出 PASS，7 张结果表（102 行轨迹结果、850 行半径结果、67 行基线、21 行分层、47 行 NAB 筛选、386 份 Exathlon 共同标注、7 套 NAB 翻转见证）与包内结果逐字段一致，与 `verification/offline-replay.json` 的记录相同。PATE 部分因需 Python 3.11，未在该环境重跑。

### 从原始归档重建

Exathlon 固定提交为 `4101f6087f902fa150e392b65c957976faa84e40`，NAB 固定提交为 `ea702d75cc2258d9d7dd35ca8e5e2539d71f3140`。仓库已含复算所需的 34 条 Exathlon 轨迹的 5 秒分格节点观测、NAB 对齐后的归档分数、事件、清单及校验值。原始高维 Spark 压缩包约 1.38 GB，可用以下可选路径重新取得；读取应用 4 的分卷文件需要 7-Zip。

```bash
python fetch.py --cache cache
python nab.py --extract
python replay.py --directory raw-replay --raw-cache cache --nab-archive cache/ea702d75cc2258d9d7dd35ca8e5e2539d71f3140.zip
```

首次下载需联网；已有相同版本的归档时可直接指定缓存和 ZIP 路径离线重建。Exathlon 先按 Git blob 核验，复跑再按 SHA-256 检查源清单；NAB 归档按固定 SHA-256 检查。注意 `fetch.py` 与 `nab.py --extract` 会重写仓库内的 `inputs/`。另附 `confirm.py`（在线复现附录中的简化确认集入口）：联网核验仓库树并生成 `confirmatory-witnesses.json`。

## 仓库结构

```
paper/                 论文 PDF 与可编辑 DOCX（build_paper.py + paper-content.json 生成）
protocol.json          主模型、边界、分组、缺失处理与敏感性设定
replay.py              在空目录完整重跑并比对
rank_audit.py          核心算法：中秩差、动态规划求最小／最大分子、回溯共同标注
verify_small.py        仅标准库的独立枚举器
audit.py / summarize.py 主实验精确求解与汇总；nab.py 为外部归档复核
verify_results.py      复核包内全部见证
check_claims.py        论文主要计数的独立核对
demo.py                在同一掩码上复分单个实例
pate_run.py            PATE 0.1.1 复分
fetch.py / prepare.py / confirm.py   从原始归档重建输入、在线确认集
inputs/                紧凑观测与事件记录（cpu/、nab/、events.csv、coverage.csv、清单）
results/               逐轨迹结果、半径结果、基线、共同标注见证、PATE 结果
verification/          原始归档重建与紧凑输入离线复跑的报告、论文数值核对结果
figures/               论文四幅图
SHA256SUMS.json        上述材料的 SHA-256
```

### 从结论追到一条轨迹

| 路径 | 内容 |
|---|---|
| `results/traces.csv` | 34 条轨迹 × 主模型对、异类模型对、去除 unknown 三种设定，共 102 行 |
| `results/radii.csv` | 开发和确认合格轨迹逐半径、逐家族的精确下界，共 850 行 |
| `results/baselines.csv`、`results/groups.csv` | 随机与单事件等基线、按应用分层与敏感性 |
| `results/witnesses.jsonl` | 386 套 Exathlon 共同标注，含物理边界、行号、方向和双方有理数 AUROC |
| `results/nab.csv`、`results/nab_witnesses.json` | 外部序列筛选、首翻半径与 7 套翻转见证 |
| `results/pate.csv` | 全部 34 条轨迹两口径的 PATE A、B 和 A−B |
| `inputs/events.csv`、`inputs/coverage.csv`、`inputs/cpu/` | 原始 109 条事件、逐轨迹覆盖与有效网格、四节点空闲率 |
| `inputs/nab_manifest.csv`、`inputs/nab/` | 47 条候选及其筛选原因、21 条合格序列的对齐分数 |

`root_delta`、`ext_delta` 和 `sharp_delta_*` 采用 A−B 方向。`envelope_min` 等整数界按“名义赢家减另一模型”定向。`strict` 表示原赢家始终严格领先，`tie_only` 表示至多能打平，`flip` 表示存在严格反例。见证 `chosen_grid` 是物理 5 秒格号闭区间，`chosen_rows` 是当前有效观测的零基闭区间。`>16` 表示在检查上限内未发生。随机预算指有效样本数，计时不参与复现一致性判断。

## 方法要点

- **固定分数，只动标签**：两模型在一条轨迹的共同有效观测上各有一列分数，候选标注是依次排列的闭区间并集，每个事件至少含一个有效观测、相邻事件之间至少留一个有效背景点。
- **整数判定**：令 wₜ = 2·rankA(t) − 2·rankB(t)，则 Δ(Y) = AUROC(A,Y) − AUROC(B,Y) = Σₜ Yₜwₜ / [2P(n−P)]，分母恒正。按名义赢家定向后，最小整数分子大于零表示始终严格领先，小于零表示存在严格翻转；全篇以整数判平。
- **动态规划与回溯**：逐事件求最小／最大总代价并回溯，得到双方共同复分的反例标注；将权重取反重跑得到最大值。
- **在物理格上移动边界**：先在 5 秒物理格上移动，再映射到有效行，避免把长缺测压缩成一次移动。
- **锐界与压力测试**：按阳性数 P 另求实际 AUROC 差的最小／最大值；双端压力测试从根因窗口出发，两个端点可在 r 个真实时间格内移动（r = 0…16），对照组只允许保持时长的平移。

## 数据与许可

- **Exathlon**（固定提交 `4101f608…`）：`inputs/cpu/` 的 CPU 分格观测与 `inputs/events.csv`、`inputs/coverage.csv` 的事件与覆盖摘录来自该数据，并在**同一数据许可 CC BY-NC-SA 4.0** 下提供；Exathlon 源代码为 Apache License 2.0。原文见 `licenses/`，引用：Jacob V, Song F, Stiegler A, et al. *Exathlon: A Benchmark for Explainable Anomaly Detection over Time Series.* PVLDB, 2021.
- **NAB 归档异常分数**（固定提交 `ea702d75…`）：源自 Numenta Anomaly Benchmark，MIT 许可，见 `licenses/NAB-LICENSE.txt`。
- **PATE 0.1.1**：从 PyPI 安装，未作改动。
- 本仓库自有代码以 MIT 许可发布，见 [LICENSE](LICENSE)。

## 与原始离线复现包的差异

原始离线复现包另带 `wheels/`（16 个 Windows x64 第三方轮子，约 110 MB），供断网安装；GitHub 仓库不含该目录，请按 `requirements-*.txt` 的锁定版本从 PyPI 安装。除此之外，仓库内文件与复现包逐字节相同（`README.md` 为改写版；`SHA256SUMS.json` 已按仓库内容重算，不含 `wheels/` 条目）。

## 引用

```bibtex
@misc{boundary-ranking2026,
  title  = {时序异常标注边界对检测器排名的影响},
  author = {刘丰恺},
  year   = {2026},
  url    = {https://github.com/Liufengkai112/boundary-ranking},
}
```
