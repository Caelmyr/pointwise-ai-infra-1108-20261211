# 操作约定

请求包是 `{"tray":"陶盘标识","request":{...}}`，标识值实际使用 ASCII 字母、数字、小数点、短横和下划线。命令 `spilldesk op` 与 `POST /ops/<action>` 接受同样的包。`routes` 和 `GET /routes` 查询工作台清单。参数或状态错误返回失败信息，符合请求格式但暂不具备工况条件时，`permit-issue` 返回 `refused` 及所测深度和原因。

## 图纸、分片和证书

- `tray-register` 的 `rows`、`columns` 是盘的行列数。`outlets` 是一组 `[行,列]`；`wells` 是观测孔名到坐标的映射。可另给 `voids` 和 `protected` 坐标，`floor` 为最低允许高度。
- `scan-upload` 接收 `scan`、`probe`、左上 `origin` 和矩形 `rows`。数字是测得高度，`null` 表示该片段未提交此位置的测量值。相同坐标两次报出不同高度会拦截整次上传。
- `scan-seal` 用 `seal` 登记参考，所有实体格必须有测量。`scan-check` 回溯到原始片段验证印记。
- `profile` 的 `state` 可选 `reference`、`live` 或 `closed`。响应记录观测孔的 `height`、`waterline`、`depth`。`profile-certify` 加 `report` 将当前维度结果定名归档，`profile-read` 可见历史数据。

## 装配、工况和交接

- `order-issue` 提交 `order`、参考 `report`、`author`、`method`（`cut` 或 `insert`）、`cell`、`destination` 和 `max_removal`。`order-approve` 提交 `order` 和独立的 `supervisor`。`fixture-apply` 通过 `order`、`operator` 执行并返回拟设与实读高度。
- `fixture-gate` 提交 `movement`、`order`、`operator` 和 `position`（`open` 或 `closed`）。夹具空闲时可维护。`fixture-detach` 使用 `operation`、`order`、`operator` 卸下处于闭合状态的可逆件。
- `permit-issue` 提交 `permit`、`well`、`mode`、`threshold`、`station`。排液与无人模式取深度上限，浸洗取下限。`permit-start` 额外绑定 `operator`；`permit-finish` 提交 `observed` 深度。
- `handoff-file` 用 `delivery`、`permit`、`receiver`、`shift` 传递已完工的数据。`handoff-ack` 使用 `delivery`、`receiver`、返回的 `digest` 及 `ack` 回签。`handoff-audit` 可从票据复核收据印记。
