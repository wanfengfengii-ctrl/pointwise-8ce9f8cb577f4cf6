# 榆湾社区口述史馆引句展示服务

校对员从定稿访谈中选取原文摘录。许可员在明确的冻结引句上登记来源许可。值班员通过发行服务排队、投递和查单，屏端服务独立记录访客实际看到的内容。馆方收场时按屏端实际顺序领回固定报告。

## 运行

使用 Python 3.11 和标准库。以下命令在项目根目录执行。

```sh
python3 -B check_project.py
python3 -B demo.py
```

回归入口由控制台物化时提供。演示会在临时目录初始化两个 SQLite 数据库，在本机启动两个 HTTP 服务并跑完一次定版、许可、投递、撤回和收场。退出时关闭服务并清理临时目录。演示输出实际业务结果和独立样例预期。

要在固定地址操作同一个展览，可在两个终端分别执行以下命令。屏端和发行端使用不同的数据库文件。`local-demo-link` 用于本机样例，实际使用时在两端设置同一私有连接令牌。

```sh
python3 -B -m display.http --db runtime/display.sqlite3 --port 8081 --link-token local-demo-link
python3 -B -m issue.http --db runtime/issue.sqlite3 --port 8080 --screen http://127.0.0.1:8081 --link-token local-demo-link --sample
```

两个服务均绑定 `127.0.0.1`。发行访问屏端内部路径时携带连接令牌。操作员通过发行入口提交原单号，屏端的 `/internal/` 路径只供发行交接。`--sample` 从 `samples/interviews.json` 按访谈号、段号补缺，保留已存在的定稿及馆方修改。再次初始化保留冻结引句、原单、撤回、实显和报告。

## HTTP 约定

场次号为 `exhibit`。请求和响应使用 UTF-8 JSON。POST 接收 JSON 对象，表中 GET 参数放在查询串。标识为非空字符串，大小写和 Unicode 码点精确比较。操作号在各自业务入口中独立。同号同参沿用原记录，同号异参返回 `409 operation_conflict`。应用错误以 `error` 字段给出。

| 方法和路径 | 输入 | 成功或业务结局 |
| --- | --- | --- |
| `GET /source` | `interview_id`, `segment_id` | 定稿段落和标题 |
| `POST /finalize` | `text`, `source` 对象，含 `interview_id`, `segment_id` | `201` 冻结引句和出处快照 |
| `GET /quote` | `quote_id` | 冻结正文及出处 |
| `POST /grant` | `grant_id`, `quote_ids` 非空数组 | 原许可号及登记范围 |
| `GET /grant` | `grant_id` | 原登记范围 |
| `GET /grants` | `quote_id` | 当前可用于新排队的 `grant_ids` |
| `POST /enqueue` | `quote_id`, `operation_id` | `ticket_id` 和本端所知状态 |
| `POST /intake` | `ticket_id` | 屏端核收 `accepted`、原终态或 `202 pending` |
| `POST /show` | `ticket_id` | `200 shown`、`409 refused` 或 `202 pending` |
| `GET /status` | `ticket_id` | 按原单查回 `accepted`、终态或 `202 pending` |
| `POST /withdraw` | `grant_id`, `operation_id` | `200 confirmed` 或 `202 pending` |
| `GET /withdrawal` | `operation_id` | 原撤回号的落实结果或 `202 pending` |
| `POST /close` | `session_id` | 固定报告，或 `202` 和待查单号 |
| `GET /report` | `report_id` | 原固定报告 |

屏端 `GET /screen` 返回 `appearance`，空屏为 `null`。`GET /screen/history` 返回按实际次序排列的 `appearances`。实显结果包括 `ticket_id`、`quote_id`、`text`、`sequence` 和 `grant_id`。`refused` 的 `reason` 为 `eligibility_exhausted`，无实显序号。显式查到拒绝时 `/status` 返回 `200`。

无效出处或摘录返回 `422 invalid_source`，无可用许可的排队返回 `422 no_eligible_grants`。两种拒绝分别不生成冻结引句和展示单。未知引用或原号返回 `404`。许可号不能改绑到不同范围。新排队在收场后返回 `409 session_closed`，已受理操作依然可按原号复领。

## 业务顺序

摘录必须是指定定稿段落中的连续原文，标点和空白原样保留。范围匹配以冻结号为准。排队保存当时可用的全部独立许可。许可员提交撤回后，发行停止把该许可纳入新单。屏端独立落实逐项失效，撤回回执和失效事实一起提交，发行查实后才确认。首次实显从原单候选中选取屏端尚有效的一项，样例采用许可号码点顺序。原资格耗尽时可以用后来新增的许可另排新单。屏端已提交的实显或拒绝按原号复领，实显后撤回保留实际使用的许可和原序号。

收场以本场原单为核对清单。未投达、尚未办理首次实显及回执不明的原单需要续办。确认拒绝可以结清。收场在固定报告前复核原单范围，报告只列实际展示行，按整数序号升序保存正文、出处、原单和当次实显许可。场内无原单可固定空报告。已签报告重开后可领回原内容。

## 固定样例

访谈 `Y01` 的 `p1` 提到渡口通电，`p2` 提到船班。令 A 同时覆盖两条摘录，B 只覆盖渡口。在撤回 A 前排两张旧单，先把渡口单送到屏端。屏端落实撤回后，给船班登记 C。渡口旧单仍能凭 B 展示，船班旧单资格耗尽。为船班另排新单后凭 C 展示，固定报告依次记录渡口旧单和船班新单。样例及回归均使用实际 HTTP 结果核对该顺序。
