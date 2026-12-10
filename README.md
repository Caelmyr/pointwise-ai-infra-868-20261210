# 林缘声学复听配对统计与降噪许可

## 本机运行

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m calltrace demo
PYTHONPATH=src python3 -m calltrace bench --size 120 --batch-size 13
PYTHONPATH=src python3 -m calltrace fuzz --repeat 20
python3 -I scripts/rehearse_shift.py /tmp/listen.sqlite
```

## 现场操作

先 `demo --state /tmp/listening.sqlite`，再 `handover --state /tmp/listening.sqlite --json '{"job":"pond-job"}'` 回读实际作业。`load` 支持 `examples/uncertain.json`，`evaluate` 读取配对和无法核实的片段组。各子命令通过 `PYTHONPATH=src python3 -m calltrace` 启动。

换卡复验：`load examples/uncertain.json` 后用 `witness --input examples/witness.json` 登记可信见证，`evaluate` 即给出所有符合见证的最大一一关联、改善占比的可达边界/支持范围和未覆盖片段。`certify` 默认 `confirmed` 模式只单独认证可确证配对（pond 先行，shelf 等待）；加 `"mode":"panel"` 做整面板保守复核，只有全体可行关联都过门槛才采用。`scripts/rehearse_shift.py` 一次性演示确定四对、见证复验、两种许可、越权拒绝与重启留档。

`serve --state PATH` 提供 HTTP 入口。`GET /routes` 返回所有操作的 URL 及请求方法。

## 可选容器

`docker compose up --build` 启动本地 HTTP 工作台。端口为 18595，状态写入挂载的 `/state`。
