# GSB 班次验收与两处故障修复说明

本文件对应 3 行 5 列陶盘班次任务，全部功能仅用 Python 3.11 标准库，离线运行。
仓库正常入口是 `python3 -m spilldesk`：命令行 `op <action>`、HTTP `/ops/<action>`
与新增的 `gsb` 验收命令共用同一个 `desk.perform` 分派和同一套盘级账本。

## 一键重跑（推荐）

在仓库根目录执行：

```sh
bash scripts/gsb_verify.sh
```

脚本依次完成：

1. `python3 -m unittest discover -s tests`（62 个测试，含两处故障的回归测试与
   端到端交接测试）；
2. `PYTHONPATH=src python3 -m spilldesk --yard yard-gsb gsb --reset`
   跑完“归档测绘 → 封盘出参考报告 → 换切法一致性矩阵 → 西侧绝对目标 2 下装 →
   读回 → 阈值 1 有人排液领票/开工/完工/回签 → 插块盘班内交接 → 重启后回签与
   开工依据复核”，报告写入 `run-gsb/gsb-report.json`；
3. 用 `op` 入口对持久化的 `yard-gsb/*.json` 账本做历史查询并硬断言
   （`handoff-audit`、`profile-read`、`fixture-receipt`、`permit-read`、
   `handoff-reopen` 等）；
4. 重跑既有 `demo` 与 `examples/profile.json`、`routes`，确认旧命令与历史查询不变。

`--reset` 只清除 `gsb-*` 盘账本，不影响默认 `yard/` 里的 commission 演示账。
也可以直接运行验收入口（每次重跑带 `--reset`）：

```sh
PYTHONPATH=src python3 -m spilldesk --yard yard-gsb gsb --reset
```

## 物理模型与本盘基准数

图纸：3 行 5 列；上下行标高均为 9，中间行 `[0,6,1,5,0]`；登记出口
`[1,0]`（标高 0）与 `[1,4]`（标高 0）；观测孔 `hole` 在中央 `[1,2]`，孔底标高 1；
坐标从 0 开始。西站传前三列（`origin=[0,0]` 的 3×3 片段），东站传后两列
（`origin=[0,3]` 的 3×2 片段）。无空位，封盘要求 15 个实体格全部有测量。

水线规则（`hydraulic/flood.py:from_outlets` 的 minimax 求解）：

- 水只沿**合并后的实体格**上下左右流动，图纸空位（不在高度表中）不可经过；
- 对观测孔，取所有可达登记出口路径上“所经最高标高”的最小值；
- 残深 = 水线 − 孔底标高；无可达出口记 `isolated`。

本盘未经加工的正确结果：

| 状态 | `[1,1]` | `[1,3]` | 到西出口鞍点 | 到东出口鞍点 | 水线 | 残深 |
| --- | --- | --- | --- | --- | --- | --- |
| 原始归档 | 6 | 5 | 6（经 `[1,1]`） | **5**（经 `[1,3]`） | **5** | **4** |
| 西侧永久开槽到绝对 2 | **2** | 5 | **2** | 5 | **2** | **1** |
| 东侧插块打开到 2 | 6 | **2** | 6 | **2** | **2** | **1** |
| 东侧插块闭合（恢复原高程） | 6 | 5 | 6 | 5 | 5 | 4 |

## 故障一：换切法改变领票结果

### 根因

旧实现 `hydraulic/service.py` 的 `compute()` 把**扫描片段集合** `pieces(book)`
传给 `calculate_parts()`，后者在每个扫描片段内部各自做洪水求解，再按点取最小值。
扫描切块是测量分块，不是物理隔断；当观测孔与某个出口的连通路径跨越片段边界时
（本任务正是中央孔在西片段、东出口在东片段，而最低鞍点 `[1,3]=5` 在东片段），
跨片路径被丢弃。于是同一份实物数据：

- 按规定的西站 3 列 + 东站 2 列切块：孔水线被算成 6、残深 **5**；
- 按整块 3×5 上传：水线 5、残深 **4**。

阈值 4 的排液票在错误切块下被拒（`standing-liquid, measured 5`），整块切法
却可领——这就是“同一盘换切法会改变领票结果”。到达顺序、等值副本同理可能
影响片段局部求解。

### 修复

`hydraulic/flood.py:calculate_parts` 与 `hydraulic/service.py:solve` 改为始终在
**合并后的完整实体表面**上调用 `from_outlets`；片段参数仅为兼容旧调用保留，
不再限制水流图。扫描合并仍由 `survey/tile.py:merge` 负责：同一全局坐标的等值
复采 `setdefault` 去重只计一次，不同值立即抛 `competing measurements at <cell>`
拦截整次上传；`scan-trace` 仍保留全部来源。

### 修复的可重跑证据

`scripts/gsb_verify.sh` 的 STEP 2/3 与 `tests/test_gsb_acceptance.py::
TestFault1CutMethodInvariance` 断言四种切法结果完全一致：

- 规定西 3 + 东 2 分片；
- 单个 3×5 整块；
- 三个行条带且按第 2、1、0 行的逆到达顺序上传；
- 西/东分片 + 西片等值副本 + `[1,1..2,2]` 等值重叠块。

四种切法的参考报告 `wells.hole` 均为
`{height:1, waterline:5, depth:4, condition:connected}`，参考印记 datum 与
surface 印记相同，阈值 4 的 `drain` 票均 `issued`。对规定分片盘额外实领
`GSB-CUT-4`（阈值 4）成功。

手工复现（任选一个空 yard）：

```sh
export PYTHONPATH=src
Y=/tmp/gsb-manual; rm -rf "$Y"; mkdir -p "$Y"
python3 -m spilldesk --yard "$Y" op tray-register --input - <<'JSON'
{"tray":"t","request":{"rows":3,"columns":5,"outlets":[[1,0],[1,4]],"wells":{"hole":[1,2]},"floor":0}}
JSON
python3 -m spilldesk --yard "$Y" op scan-upload --input - <<'JSON'
{"tray":"t","request":{"scan":"west3","probe":"west","origin":[0,0],"rows":[[9,9,9],[0,6,1],[9,9,9]]}}
JSON
python3 -m spilldesk --yard "$Y" op scan-upload --input - <<'JSON'
{"tray":"t","request":{"scan":"east2","probe":"east","origin":[0,3],"rows":[[9,9],[5,0],[9,9]]}}
JSON
python3 -m spilldesk --yard "$Y" op scan-seal --input - <<'JSON'
{"tray":"t","request":{"seal":"s"}}
JSON
python3 -m spilldesk --yard "$Y" op profile --input - <<'JSON'
{"tray":"t","request":{}}
JSON
# 期望 wells.hole = {"height":1,"waterline":5,"depth":4,"condition":"connected"}
python3 -m spilldesk --yard "$Y" op permit-issue --input - <<'JSON'
{"tray":"t","request":{"permit":"cut4","well":"hole","mode":"drain","threshold":4,"station":"wash"}}
JSON
# 期望 status = issued, reading.depth = 4
```

## 故障二：维修单目标标高被下装成去料量

### 根因

`fixture/mount.py:target_height` 旧实现为 `return original - instruction.destination`，
把工单的 `destination` 当成“去料量”做减法。工单约定 `destination` 是**绝对标高**
（`workorder/instruction.py:Instruction.check_range` 一直按
`travel = baseline - destination` 核对去料余量与 floor）。本任务西侧单
`[1,1]` 原高程 6、批准绝对目标 2、`max_removal=5`：正确去料 = 6 − 2 = 4。
旧机床路径却下发 `6 - 2 = 4` 作为拟设标高，回执
`{nominal:2, before:6, readback:4}`，现场读回 4 而非 2；加工后残深 3，
阈值 1 的有人排液被拒。演示账 `demo` 因选用 `destination=3`、基线 6
（`6-3` 恰好等于 3）而掩盖了该缺陷。

### 修复

`fixture/mount.py:target_height` 直接返回 `instruction.destination`（绝对目标）；
去料量仍由原高程核对：下单时 `check_range` 校验 `baseline-destination`
为正且不超过 `max_removal`、目标不低于 `floor`，下装时
`physical_bounds` 再次用 `original-result` 校验。`fixture-apply` 回执新增
`removal = before - readback` 与 `datum:"absolute-elevation"`，便于值班员核对。

### 修复的可重跑证据

验收流程对主盘 `gsb-west` 单独下装西侧订单 `GSB-W-CUT2`（不安装东侧插块）：

```json
{"tray":"gsb-west","request":{"order":"GSB-W-CUT2","report":"GSB-W-REF",
 "author":"tech-mill","method":"cut","cell":[1,1],"destination":2,"max_removal":5}}
```

批准（监督人须与作者不同）后 `fixture-apply` 的回执为：

```json
{"nominal":2,"before":6,"readback":2,"removal":4,"datum":"absolute-elevation","revision":1}
```

`height-read [1,1] state=live` = 2、`state=reference` = 6；`profile state=live`
的孔读数为水线 2、残深 1；随后阈值 1 的 `permit-issue GSB-MAIN-DRAIN`
返回 `issued`。回归测试见
`tests/test_gsb_acceptance.py::TestFault2AbsoluteDestination`
（在 pristine HEAD 上这两个故障测试均按上述旧数值失败，修复后通过）。

## 交付策略与另外两种工况的业务核对

承担策略：**西侧 `[1,1]` 永久开槽到绝对标高 2**（验收主盘 `gsb-west`，
只下装这一张工单）。该策略下装配后残深恰为 1，有人排液
`GSB-MAIN-DRAIN`（threshold=1，operator `op-lin`）完成
start→finish(observed=1)→`handoff-file GSB-MAIN-D1`→
`handoff-ack STAMP-MAIN-1`，收件台 `handoff-audit` 复核开工依据
（revision 1、表面印记、预测残深 1）`matches=true`，回签可原样重读。

用业务入口（`permit-issue`，拒绝不立票）核对同盘另外两种工况：

| 工况 | 提交条件 | 现场证据（西切后） | 业务入口结论 | 原因 |
| --- | --- | --- | --- | --- |
| 无人排液 `overnight` | threshold=1 | 残深 1 | **可领（`issued`，票 `GSB-MAIN-NIGHT`）** | 残深 ≤1 边界满足；本盘未装可逆插块，“装有插块不得无人排液”的禁令不触发 |
| 浸洗 `soak` | threshold=4 | 残深 1 | **不能领（`refused: insufficient-hold`，票不归档）** | 浸洗要求插块闭合且残深 ≥4；西切策略没有可逆闸（`fixture-read.insert=null`），且残深只有 1，两个条件都不满足 |

对照：若改选东侧插块策略，则打开到 2 时有人排液可过（残深 1），但
`overnight` 因 `insert is not None` 一律 `requires-attended-insert`；
闭合后残深 4，`soak` threshold=4 可过（`gate` 闭合状态下签发）。
验收脚本的插块盘时间线即该形态的班内交接验收。

## 班内交接验收盘 `gsb-handover`（同形可逆插块）

同一 3×5 图纸与西/东分片归档，东侧 `[1,3]` 装可逆插块工单
`GSB-H-PLUG`（`destination=2` 是**打开位的绝对标高**；闭合由 overlay
恢复参考面原高程 5）。时间线（全部由 `gsb.py` 经 `perform` 执行，
`scripts/gsb_verify.sh` 可重跑）：

1. 下装回执 `{nominal:2, before:5, readback:2, removal:3}`；落座默认
   `closed`，`height-read [1,3]`=5；`fixture-gate GSB-H-OPEN open`
   后 revision=2，现场孔残深 1（证明分片修复后插块路径也能跨片生效）。
2. 插块开着时完成排液票 `GSB-H-DONE`（cap 1，operator `op-an`，
   observed=1），投递 `GSB-H-D1`，收件人 `recv-yu` 回签 `STAMP-H1`
   （digest `4ff63859…`，以当次运行为准）。
3. 仍在打开态签发两张未开工有人排液票：
   - `GSB-H-CAP1`：threshold=1，签发依据 revision 2 / 打开表面 /
     签发预测残深 1；
   - `GSB-H-CAP4`：threshold=4，签发依据 revision 2 / 打开表面 /
     签发预测残深 1（其原审批上限为 4）。
4. 交班清洁 `fixture-gate GSB-H-CLOSE-CLEAN closed` → revision 3，
   插块闭合恢复原面，现场孔读数回到水线 5、残深 4。
5. 两名申请人持原票开工，系统按**各票冻结的原审批条件**对当前现场读回
   重新判定（`permit-ready` 与 `permit-start` 共用 `permit/service.field_check`）：
   - `GSB-H-CAP1`（`op-chen`）：`permit-ready` blockers=
     `['condition-standing-liquid']`，开工证据 depth=4/revision=3；
     `permit-start` 拒绝：
     `permit GSB-H-CAP1 cannot start on the current field readback:
     standing-liquid (measured depth 4, ticket limit 1)`。
     票保持 `issued`、`began=null`、无 `start_basis`。**不能开工**。
   - `GSB-H-CAP4`（`op-zhao`）：4 ≤ 4 边界包含，`permit-ready.ready=true`；
     按**原票号**开工成功，写入 `start_basis`：revision 3、闭合表面印记、
     完整有效高度表与读数 `{height:1, waterline:5, depth:4}`。
     重复开工（同一 operator）返回同一票据；换 operator 被拒
     `already assigned to a different operator`。
6. `GSB-H-CAP4` 完工 observed=4（重复同值完工幂等，异值仍拒绝）；
   随后 `fixture-gate GSB-H-REOPEN open` → revision 4，插块重新打开。
7. 用**新的 `TrayStore` 实例**模拟收件台重启后的进程：
   `handoff-file GSB-H-D2`（文档同时绑定签发依据 `predicted=1/surface=
   打开印记` 与实际开工依据 `start_predicted=4/start_surface=闭合印记/
   start_reading=…`）→ `handoff-read` 核对 → `handoff-ack STAMP-H2`
   回签；重复回签同 digest 同 ack 返回同一记录，换 ack 拒绝；重复
   `handoff-file` 文档与 digest 不变。
8. `handoff-audit GSB-H-D2` 从存档的开工表面高度重新执行 minimax 求解，
   复算 `{waterline:5, depth:4}` 与归档开工读数一致（`matches=true`，
   revision 3）；`GSB-H-D1` 同样复核为打开态 depth 1/revision 2。
   `handoff-reopen [GSB-H-D2,GSB-H-D1]` 全部 `verified=true`；
   早先 `GSB-H-D1` 的回签记录与 digest 与回签当时逐字节一致
   （脚本内 `canonical` 比较），`handoff-ledger` 两张投递均 acknowledged。

## 常用历史查询（账本持久、可离线重开）

```sh
export PYTHONPATH=src
YARD=yard-gsb
python3 -m spilldesk --yard "$YARD" op handoff-audit --input - <<'JSON'
{"tray":"gsb-handover","request":{"delivery":"GSB-H-D2"}}
JSON
python3 -m spilldesk --yard "$YARD" op profile-read --input - <<'JSON'
{"tray":"gsb-west","request":{"report":"GSB-W-REF"}}
JSON
python3 -m spilldesk --yard "$YARD" op fixture-receipt --input - <<'JSON'
{"tray":"gsb-west","request":{"order":"GSB-W-CUT2"}}
JSON
python3 -m spilldesk --yard "$YARD" op permit-read --input - <<'JSON'
{"tray":"gsb-handover","request":{"permit":"GSB-H-CAP4"}}
JSON
python3 -m spilldesk --yard "$YARD" routes
```

运行产物：`yard-gsb/gsb-*.json`（盘账本，含锁文件）与
`run-gsb/gsb-report.json`、`run-gsb/resp/*.json`（脚本各步响应）。
这些目录已在 `.gitignore` 中。

## 测试

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

新增/修改的关键测试：

- `tests/test_gsb_acceptance.py`：故障一四种切法不变量、故障二绝对目标、
  `run_gsb` 全流程报告、持久账本新实例审计、`gsb --reset` CLI 重跑；
- `tests/test_permit.py`：把旧的“装配 revision 一变就禁止开工”测试改为
  “开工时按现场读回重新核对原票条件；仍满足可按原票号开工并固化开工依据，
  不满足则拒绝且票据不变”。

既有 51 个测试的其余断言与 README 的 `demo`、HTTP、bench、fuzz 入口全部保持通过。
