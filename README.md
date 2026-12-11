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
