# 复听册与归档处理

`load` 的 JSON 对象含 `trial`、`processor`、`rows`。评分行含唯一 `clip`，分域 `sector` 为 `pond` 或 `shelf`，经过处理前或处理后的 `stage` 为 `before` / `after`，`value` 为 0 到 10 整数，另有 `listener`、`source` 和现场配对 `link`。`evaluate` 在同一分域内识别各一条的两侧关系，报告无法确认的组及可比较的配对计数。

`certify` 接受 `certificate`、`trial` 和 `rule`。规则是整数 `minimum_pairs` 和分数字符串 `threshold`。确认采纳时保存许可中的每片旧录音和对照片段。`apply` 接受 `job`、`certificate`、`clip`、`sector`、`processor`，提交成功会建立持久化作业。`manifest` 接收 `jobs` 和 `processor`，把已登记的作业提供给后续的录音处理流程。
