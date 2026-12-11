# 陶盘排液测绘台

用 Python 3.11 在工程根目录运行，依赖仅为标准库。

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m spilldesk --yard yard demo
PYTHONPATH=src python3 -m spilldesk --yard yard op profile --input examples/profile.json
PYTHONPATH=src python3 -m spilldesk --yard yard op handoff-read --input examples/handoff.json
PYTHONPATH=src python3 -m spilldesk bench --width 21 --count 8
PYTHONPATH=src python3 -m spilldesk fuzz --count 20 --seed 12
```

试运行使用 `commission` 陶盘。初始低点残深为 5，开槽完成后为 2。排液台可领取工单，提交完工观察，收件台以交接摘要回签。使用同一个 `--yard` 可持续读取已归档资料。

## GSB 班次验收（3×5 陶盘：换切法不变量 + 绝对标高下装修复）

一键重跑完整验收（62 个测试 + 归档测绘→装配→领票→完工→回签 + 插块盘班内交接，离线）：

```sh
bash scripts/gsb_verify.sh
```

或直接运行值班员入口（专用 `yard-gsb` 账本，`--reset` 可重复执行）：

```sh
PYTHONPATH=src python3 -m spilldesk --yard yard-gsb gsb --reset
```

验收覆盖：西站前三列/东站后两列分片与整块、行条带逆序、等值副本四种切法报告一致，阈值 4 仍可领排液票；西侧 `[1,1]` 工单 `destination=2` 按**绝对标高**单独下装并读回 2、按阈值 1 完成有人排液回签；并在同形可逆插块盘上验收交班闭闸后原票按现场证据重新核对（cap 1 拒开、cap 4 按原票号开工）、重启后回签与开工表面/预测残深复核、旧回签印记原样可读、重复请求幂等。详见 [GSB 验收说明](docs/GSB_ACCEPTANCE.md)。

## HTTP 台位

```sh
PYTHONPATH=src python3 -m spilldesk --yard yard serve --port 8080
curl http://127.0.0.1:8080/healthz
curl http://127.0.0.1:8080/routes
curl -H 'Content-Type: application/json' --data @examples/profile.json http://127.0.0.1:8080/ops/profile
```

两种入口共享请求结构。命令行的 `op` 从标准输入或 `--input` 文件读取一个对象。操作说明见[接口约定](docs/SPEC.md)和[工作台设计](docs/DESIGN.md)。

## 可选容器部署

```sh
docker compose up --build
```

Compose 在本机端口 22620 提供一个 `app` 服务，盘体账本写入 `tray-journals` 卷。
