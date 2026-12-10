# 复听册与归档处理

`load` 的 JSON 对象含 `trial`、`processor`、`rows`。评分行含唯一 `clip`，分域 `sector` 为 `pond` 或 `shelf`，经过处理前或处理后的 `stage` 为 `before` / `after`，`value` 为 0 到 10 整数，另有 `listener`、`source` 和现场配对 `link`。`evaluate` 在同一分域内识别各一条的两侧关系，报告无法确认的组及可比较的配对计数。改善判定严格为正：`delta == 0` 记为持平而非改善。

`certify` 接受 `certificate`、`trial` 和 `rule`。规则是整数 `minimum_pairs` 和分数字符串 `threshold`。确认采纳时保存许可中的每片旧录音和对照片段。`apply` 接受 `job`、`certificate`、`clip`、`sector`、`processor`，提交成功会建立持久化作业。`manifest` 接收 `jobs` 和 `processor`，把已登记的作业提供给后续的录音处理流程。

## 换卡区域与可信见证

换卡会让同一分域内若干条 `link` 塌缩成一个无法仅凭评分行确认的组（`ambiguous-label`）。评分行里的旧细标签不能被回填为确定证据；只有 `witness` 操作登记的可信见证册能提供候选关系。见证 JSON 含 `trial`、`witness` 与 `links`，每条 link 给出 `before`、`after`、`sector`、`station`、`window`。只有同站、同窗、同分域且落在某个未决组内部的候选才会进入比较；见证不得重开已有确定配对。同一见证册重复登记是幂等的，内容变更会冲突。

对每个未决组，工作台枚举所有符合见证的一一关联：每段录音在一次对应中至多使用一次，并保留覆盖片段最多（最大基数）的匹配。输出包含：

- `improved_bounds` 与 `improved_support`：在所有最大匹配上可达到的改善计数/占比的边界与完整支持范围；
- `maximum_matchings` 与 `matchings`：最大匹配数量及其具体配对（数量过多时只保留可复核的前若干条，边界仍精确）；
- `forced_pairs`、`candidate_edges[].participation`（`forced` / `possible` / `excluded`）与 `edge_status`，把“配对未决”和真正的非改善边（如负 delta）分开；
- `uncovered_clips`：无法进入任何最大匹配的片段，始终单列，不被强行配对。

面板级 `panel` 汇总确定配对与各可行组，给出整面板改善占比的可达边界、支持范围、未覆盖片段和未决组。到达顺序、分批、源文件排序都不改变这些边界（全部按排序后的身份做子集动态规划）。

## 两种许可

`certify` 的可选 `mode` 为 `confirmed`（默认）或 `panel`。

- `confirmed`：只把可确证的细配对写进 `scope`，可按片段单独认证（例如让 pond 片段先进入 `quiet-v2`，shelf 继续等待）。面板级未决以 `panel_reservations` 形式留档，不阻塞确证片段，但任何猜测关联的分数都不能放行片段。
- `panel`：保留整面板作为原比较对象，存下反映全部可行配对的整面板结论。只有对全体可行关联都满足门槛（`panel_threshold.all_matchings_pass`）且没有未覆盖片段时才实际采用，否则整面板留置（受理结果可能是全部留在原处理器）。采用时授权覆盖到的全部旧侧片段：确定配对保留具体对照片段，仅由可行见证到达的片段 `paired_after` 为 `null`，作业交接以 `pairing_status: panel-feasible` 标明其关联仍未决，绝不伪造单条猜测配对。未决身份另以非阻塞的 `panel_reservations` 留档。

`apply` 与 `manifest` 的下游检查保持真实：即便已发证，作业仍须匹配证书声明的旧侧片段、分域和处理器；换册复听或重启都不会改变先前作业和证书的原始依据。
