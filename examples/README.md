# 复听样本

`demo` 建立来源清楚的四个配对。`uncertain.json` 记录相同的原评分，但 shelf 的两条记录丢失细颗粒关联。配对见证由 `witness.json` 给出，记录两个阶段可能属于同一物理播放片段的候选。`certify-uncertain.json` 和 `apply-uncertain.json` 提供评审及后续作业请求。

## 复验顺序

```sh
PYTHONPATH=src python3 -m calltrace load    --state /tmp/listen.sqlite --input examples/uncertain.json
PYTHONPATH=src python3 -m calltrace witness --state /tmp/listen.sqlite --input examples/witness.json
PYTHONPATH=src python3 -m calltrace evaluate --state /tmp/listen.sqlite --json '{"trial":"uncertain"}'
# 默认 confirmed：只认证 pond，shelf 等待
PYTHONPATH=src python3 -m calltrace certify --state /tmp/listen.sqlite --input examples/certify-uncertain.json
# 整面板保守复核（本例被留置）
PYTHONPATH=src python3 -m calltrace certify --state /tmp/listen.sqlite --json '{"certificate":"uncertain-panel","trial":"uncertain","mode":"panel","rule":{"minimum_pairs":2,"threshold":"7/8"}}'
# shelf 申请会被 scope 检查拒绝
PYTHONPATH=src python3 -m calltrace apply   --state /tmp/listen.sqlite --input examples/apply-uncertain.json
```

本例 shelf 两条片段的边际与原班次相同，但可行的最大一一关联有两条：一条有两个改善、一条只有一个（含一条 delta=-4 的真正非改善）。因此 7/8 门槛只在部分可行关联上满足，整面板不能采用；改善占比的可达边界为 3/4 到 1。
