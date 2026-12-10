# 林缘声学复听配对统计与降噪许可

## 本机运行

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m calltrace demo
PYTHONPATH=src python3 -m calltrace bench --size 120 --batch-size 13
PYTHONPATH=src python3 -m calltrace fuzz --repeat 20
```

## 现场操作

先 `demo --state /tmp/listening.sqlite`，再 `handover --state /tmp/listening.sqlite --json '{"job":"pond-job"}'` 回读实际作业。`load` 支持 `examples/uncertain.json`，`evaluate` 读取配对和无法核实的片段组。各子命令通过 `PYTHONPATH=src python3 -m calltrace` 启动。

`serve --state PATH` 提供 HTTP 入口。`GET /routes` 返回所有操作的 URL 及请求方法。

## 可选容器

`docker compose up --build` 启动本地 HTTP 工作台。端口为 18595，状态写入挂载的 `/state`。
