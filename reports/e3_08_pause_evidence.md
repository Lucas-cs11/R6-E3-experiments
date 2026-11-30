# E3-08 敏感性波次暂停证据（2026-11-30）

- 指令：用户要求暂停所有实验；本文件仅保存/核对暂停现场，不恢复、不重跑、不再 dispatch、不改 release。
- 暂停基线：**冻结当前 release `e3-08-ledger` 的 51,515 行现场**；`e3_08_shards_init.tar.gz` 的 58,320 行仅作初始规模参照，**不作为已交付结果**。
- 快照时间（UTC）：`2026-11-30T05:24:53Z`；16 个 shard 本地副本与 release 资产 SHA-256 全部一致（`all_16_match=True`）。

## 1. 总量对账（58,320 行口径）

| 项目 | 行数 | 说明 |
|---|---:|---|
| EXHAUSTED_FOR_MODEL | 47095 | 当前 release 台账中的终态行 |
| NOT_EXECUTED | 4420 | 暂停时仍未执行行 |
| MISSING（台账完整性缺口） | 6805 | 初始 58,320 − 当前 51,515；**不是** NOT_EXECUTED，也不是已执行行 |
| 合计 | 58320 | 与初始 58,320 对齐 |

**口径说明：**
- 当前 release 实际总行数 **51,515**，不是 58,320；16 个 shard 中有 6 个短行（shard_010—015）。
- 当前 `v_L` 分布：`1`=32081、`PERP`=15014、空=4420。
- `20,970` 是 **历史首波计数**（commit `b2dc1cb` 记录），**不是当前完成数**；当前 release 不能标为 20,970 完成。
- `ValueError: invalid literal for int() with base 10: ''` 与短行只作为**待核实线索**，本文件不将其写成已证实根因。

## 2. 16 分片现场（行数 / 状态 / SHA-256 / 缺口）

| shard | rows | EXHAUSTED | NOT_EXECUTED | missing vs 3645 | SHA-256 |
|---|---:|---:|---:|---:|---|
| shard_000.csv | 3645 | 3645 | 0 | 0 | `8d0b76f95fe91509cd93cf1ec5e216ea70fa9af137347e32b43f0cdf0604a69c` |
| shard_001.csv | 3645 | 3645 | 0 | 0 | `b7adc6cad26f4c00385aa2794a20028521dc2931c984af71078d2d817a6cf6e3` |
| shard_002.csv | 3645 | 3645 | 0 | 0 | `5baf15cd849ade81edc0b923250ac42ae0838245667a5844d700376ca57b970e` |
| shard_003.csv | 3645 | 3645 | 0 | 0 | `1689dbdf7747bf3273e8268ef9fe87c6df07cf93a5b61495f8c471767f7c8d84` |
| shard_004.csv | 3645 | 3645 | 0 | 0 | `bb3c07602fa1a1e3198a8b89c6affc64ea97cf0f15e9d84f6de8c42d28d5e397` |
| shard_005.csv | 3645 | 3645 | 0 | 0 | `e5eccc2188ddd32da7070aa864b1b899bdf16d09160181efab9541dc54c4a09d` |
| shard_006.csv | 3645 | 3645 | 0 | 0 | `5b2e2a8af29a59e3a224e5535459612c33063631f394798c5c141928379ca302` |
| shard_007.csv | 3645 | 3217 | 428 | 0 | `bc040143ec2640a0a821ff6c1513db7dbdb9122490a34b6761eb6794c9245c45` |
| shard_008.csv | 3645 | 3487 | 158 | 0 | `e0347d9783d348a13627fb6e4e52192a5779ccda0ed393a0b52a82abc76755b6` |
| shard_009.csv | 3645 | 2260 | 1385 | 0 | `ea4454bc01197636ae76165463150bfa66c045b6a89708a638d525db85dc46b8` |
| shard_010.csv | 2789 | 2789 | 0 | 856 | `f0466be8749fb1ecc5f2304c580cac644657e8c1b49afed0e8daa18240614c8a` |
| shard_011.csv | 2646 | 2646 | 0 | 999 | `5e1573233794424939cf6b63332e05120638dbb8fb123b0d645073dc81108b7c` |
| shard_012.csv | 2723 | 2723 | 0 | 922 | `0529c07757864011787fa09939fb5fcfbf2354d3d961c6a70e3a11164c30f6c3` |
| shard_013.csv | 2364 | 2157 | 207 | 1281 | `ff641529fd4e61957c33605572ec3dda35ea326c2f6f94f4c6f07a3a1626468d` |
| shard_014.csv | 2301 | 2301 | 0 | 1344 | `d426da9783b2751e1316f4bca0ba2a91f72612c41a6c036344bf8addf99efab2` |
| shard_015.csv | 2242 | 0 | 2242 | 1403 | `838755a0f6b27bddd99b3bdd56712c2f5a5a12c18e0221b12d79e735342f7dda` |
| **total** | **51515** | **47095** | **4420** | **6805** | — |

缺失行按 shard：shard_010.csv −856、shard_011.csv −999、shard_012.csv −922、shard_013.csv −1281、shard_014.csv −1344、shard_015.csv −1403

## 3. 冻结与核验方式
- 本地冻结副本：`/tmp/e3_08_monitor/paused_state/shard_*.csv`（16 文件）；清单：`/tmp/e3_08_monitor/pause_evidence/paused_ledger_manifest.json`。
- 核验：逐个 shard 计算 SHA-256，并与 GitHub release asset 的 `digest`/`size` 比对；16/16 完全一致。
- 未写入、未替换 release 资产；未恢复 init tar；未再运行任何实验。
- 初始参照：`e3_08_shards_init.tar.gz` 为 16×3,645=58,320 行，仅用于计算 6,805 缺口，**不是交付基线**。

## 4. 不交付/不声明
- 不声明 E3-08 完成；不声明 58,320 行已交付；不声明 20,970 为当前完成数。
- 6,805 行缺失作为台账完整性缺口单独保留；短行原因待后续核实，不在本文件下结论。
- 后续如恢复：必须先由范围负责人决定是否修复/重建缺失 6,805 行，再决定是否继续波次。
