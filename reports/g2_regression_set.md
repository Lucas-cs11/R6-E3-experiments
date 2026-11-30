# G2 新端到端回归集（10 类场景）

**状态**：已完成，137 项测试全绿
**实现**：`implementations/subject/g2_regression.py`（真实 PN 引擎证据）
**测试**：`tests/regression_e2e/` + `tests/test_regression_e2e.py`

## 10 类场景覆盖

| 场景 | 用例数 | 关键验证点 |
|---|---|---|
| same_fire | 4 | 完成与故障同次发射 |
| clock_reset | 4 | 中间标识打断时钟重置 |
| immediate_conflict | 4 | 即时冲突与额外可使能选择 |
| endpoint | 4 | 故障后完成期限/时域端点 |
| completion_distinction | 4 | 未完成与合法完成区别 |
| dbm_split | 4 | DBM 混合区域精确拆分 |
| observation_injectivity | 4 | 实际观测值（非路径 ID）单射 |
| probability_evidence | 5 | 概率无效证据 |
| reachable_loop | 3 | 可达循环不当作穷尽 |
| deep_path | 4 | 深度>9 合法完成路径 |

## 证据等级

- 每用例附真实引擎输出（replay/BFS/LP/run_path）
- 模型 SHA-256 绑定
- 完备证书含 scope/complete/reason
- 反例轨迹或穷尽证明

## 与历史 16 微模型的关系

本回归集为**新建**，与丢失的 16 个历史微模型分开登记。历史微模型保持 `NOT_RUNNABLE_PROVENANCE`，不伪造重跑。
