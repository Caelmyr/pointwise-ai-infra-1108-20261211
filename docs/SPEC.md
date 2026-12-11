# 操作约定

请求包是 `{"tray":"陶盘标识","request":{...}}`，标识值实际使用 ASCII 字母、数字、小数点、短横和下划线。命令 `spilldesk op` 与 `POST /ops/<action>` 接受同样的包。`routes` 和 `GET /routes` 查询工作台清单。参数或状态错误返回失败信息，符合请求格式但暂不具备工况条件时，`permit-issue` 返回 `refused` 及所测深度和原因。

## 图纸、分片和证书

- `tray-register` 的 `rows`、`columns` 是盘的行列数。`outlets` 是一组 `[行,列]`；`wells` 是观测孔名到坐标的映射。可另给 `voids` 和 `protected` 坐标，`floor` 为最低允许高度。
- `scan-upload` 接收 `scan`、`probe`、左上 `origin` 和矩形 `rows`。数字是测得高度，`null` 表示该片段未提交此位置的测量值。相同坐标两次报出不同高度会拦截整次上传。
- `scan-seal` 用 `seal` 登记参考，所有实体格必须有测量。`scan-check` 回溯到原始片段验证印记。
- 水线在**合并后的完整实体表面**上按四邻接 minimax 求解（到所有登记出口的路径最高标高取最小），与扫描片段切法、上传顺序、等值副本无关；等值坐标合并只计一次，冲突上传整次拦截。空位无底面、不可通水。
- `profile` 的 `state` 可选 `reference`、`live` 或 `closed`。响应记录观测孔的 `height`、`waterline`、`depth`（无通路为 `null` 且 `condition=isolated`），并附带 `heights`/`levels`。`profile-certify` 加 `report` 将当前维度结果定名归档，`profile-read` 可见历史数据。

## 装配、工况和交接

- `order-issue` 提交 `order`、参考 `report`、`author`、`method`（`cut` 或 `insert`）、`cell`、`destination` 和 `max_removal`。`destination` 是**绝对标高**（下装目标读回值），去料余量按原认证高程 `baseline - destination` 核对；`fixture-apply` 回执的 `readback` 等于该绝对目标，`removal=before-readback`。`order-approve` 提交 `order` 和独立的 `supervisor`。`fixture-apply` 通过 `order`、`operator` 执行并返回拟设与实读高度。
- `fixture-gate` 提交 `movement`、`order`、`operator` 和 `position`（`open` 或 `closed`）。夹具空闲时可维护。`fixture-detach` 使用 `operation`、`order`、`operator` 卸下处于闭合状态的可逆件。
- `permit-issue` 提交 `permit`、`well`、`mode`、`threshold`、`station`。排液与无人模式取深度上限，浸洗取下限。`permit-start` 额外绑定 `operator`；`permit-finish` 提交 `observed` 深度。
- 开工不以装配修订号一变即拒：`permit-start`（及 `permit-ready`）按票上冻结的 `mode/threshold` 与当前 `live` 装配现场读回重新判定（`drain/overnight` 为 `depth <= threshold`，`soak` 要求插块闭合且 `depth >= threshold`，装有插块禁止 `overnight`）；仍满足则按原票号开工，并在票内固化 `start_basis`（开工修订号、表面印记、完整有效高度表与水线/残深读数），不满足则返回 `condition-<reason>` 拒绝且票据保持 `issued`。同一 operator 重复开工幂等。
- `handoff-file` 的回签文档同时保存签发依据（`predicted`/`surface`/`issued_revision`）与实际开工依据（`start_predicted`/`start_surface`/`start_reading`/`start_revision`）；`handoff-audit` 用开工快照高度重新求解 minimax 水线并返回 `start_basis.matches`。回签 digest 不可变，重复 ack 同摘要同印记幂等。
- 仓库根目录 `bash scripts/gsb_verify.sh`（或 `PYTHONPATH=src python3 -m spilldesk --yard yard-gsb gsb --reset`）重跑 3×5 班次全流程验收与两处故障回归，说明见 [GSB_ACCEPTANCE.md](GSB_ACCEPTANCE.md)。
- `handoff-file` 用 `delivery`、`permit`、`receiver`、`shift` 传递已完工的数据。`handoff-ack` 使用 `delivery`、`receiver`、返回的 `digest` 及 `ack` 回签。`handoff-audit` 可从票据复核收据印记。
