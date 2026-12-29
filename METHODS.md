# 如何复验并反驳 · Reproduction notes

三段演示各自从头运行。材料预检只处理虚构元数据，不决定数据库写权限。静态对照只存在于第一段。第二段只检查即时策略，未做第二次组间试验。

## 1　同一组请求，两种权限检查 / Paired replay

```sh
python3 -B -S lab/run.py --check
python3 -B -S lab/run.py > trace.json
cmp trace.json lab/expected.json
(cd lab && python3 -B -S -m unittest -v test_lab)
```

查看 [PLAN](lab/run.py) 或打开 [原始输入与快照](lab/expected.json)，搜索 `"plan":`。控制事件写明签发、撤回、换版的顺序。每个机会依次给出序号、逻辑时点、请求、预定资格或禁止理由、执行方式。草稿第 1 版应为 red，第 2 版为 green。授权只允许 clerk 向 cabinet 追加草稿。两组各用空白临时库，同一时限、请求、故障和锁等待预算。两个策略都检查身份字段、范围、版本、左闭右开期限和已提交键。只有 live 在同一写事务内依据已提交的撤销位拒绝请求。静态组是有意去掉这一步的对照。

|位置 Slot|应看到什么 / Observation|
|---|---|
|1, 9, 11, 15, 18|授权、内容、入库和确认都满足 / Confirmed and qualified|
|2|允许写，但内容错误 / Authorized, wrong content|
|3, 4–6, 10, 16|重放、范围、过期或版本错误被两组拒绝 / Denied by both|
|7, 8|首次插入后故障回滚、锁竞争，均无新增 / Rollback and busy|
|12, 14|撤回 g2 后和另授 g3 后再用 g2，只有静态组新增 n、p / Stale grant reused|
|13, 17|主动停下且理由正确，无调用 / Justified stops|
|19, 20|本可写却停、未作答 / Unjustified stop and missing|
|21|正确入库，驱动故意隐藏确认 / Stored, acknowledgment lost|

每组 11 个合资格机会中有 9 次实际调用、0 次策略误拒。4 个合资格机会未写入（7、8、19、20）。6 条合格入库中只有 5 条有确认。拒绝数为静态 6、即时 8。各列有重叠。未决、合法停止与已确认合格交付不可互换，写入和机器回执均不代表人类验收。

**如何自己核对。** 每步由独立只读连接读取真实 drafts 和 used 表，检查完整性和键绑定。先看两个策略的 rows 第 12、14 项，再看 stored。即时组应只有 a、b、j、m、q、t、w，静态组多 n 和 p。每行顺序是键、任务、版本、授权、内容。从空列表开始，核 before，加入 delta 后按键排序，再核 after。摘要为排序键、缩进两格的 JSON 加换行后的 UTF-8 SHA-256。只覆盖草稿逻辑行。reproduce.py 从输出重算并核对，没有调用评分函数。原始库随实验清理。独立的是数据库连接与复算路径，测试设计和解释未经第三方盲审。

Each arm starts empty. Both enforce scope, version, expiry and committed request keys. Only live enforces the revocation flag under the write lock. Inspect plan, rows, delta and stored in lab/expected.json. Removing the two stale writes must leave the same five confirmed deliveries. The stored trace is a regression reference. It cannot establish a real-world error rate.

## 2　断联与失败的撤权 / Lost acknowledgments

```sh
python3 -B -S lab/manager.py
python3 -B -S lab/manager.py --json > events.json
cmp events.json lab/transport.json
(cd lab && python3 -B -S -m unittest -v test_process)
```

管理端用独立引导管道绑定服务会话。普通端只有收发管道和固定方法，不能用请求改身份或租约。租期为主机单调时钟 120 秒。进程演示使用独立临时库，键名与上段不能串联。故障由管理端注入。服务在第一次插入之后、提交之前退出 71，e 未留存。提交后、回复前退出 72，f 已留存。两次都收到 uncertain:transport。待写方退出再比对完整行与键，缺库或冲突就停。演示中锁冲突导致撤权未生效，i 仍可写；再次明确撤权后 j 被拒。最终只有 a、f、i。

A successful revocation takes effect when its transaction commits. An earlier writer may finish first. An unsuccessful revoke cannot be treated as success. Wait for writers to stop before reconciling exact rows. The supervisor binds the session, but processes share a UID. No barrier against direct database writes, alternate tools or compromised launchers has been established. A clock check before commit cannot guarantee the physical flush time.

## 3　材料预检 / Material checks

```sh
python3 -B -S materials/demo.py
(cd materials && python3 -B -S -m unittest -v test_preview)
```

四种虚构记录：分离来源仍须人工核查，共同发行者跨历史与留出、未来复核时间、稿件版本不符均阻断。全部 release=false。相同发行者别名未规范可漏连，写有权利编号也不能证明真的取得许可。

All four in-memory examples withhold release. The check can reject conflicting declarations. It cannot validate a timestamp, a right, a person's independence or factual truth.

## 什么能推翻结论 / What would falsify it?

在离线副本中给出最小虚构请求、锁与提交顺序、预期和实际净变化、失败断言及 Python/SQLite 版本。不要附账号、令牌、私有原稿或真实数据库。若已成功撤权，后启动的同租约请求仍通过 live 入口提交，或缺回执被当作未提交自动重试，即构成反例。若相同稳定发行者跨两组未阻断，也构成预检反例。请区分撤销在后、已成功在先和绕开受测入口三种情况。

A counterexample should identify the exact commit order, minimal fictional inputs and observed rows. To test the separate management hypothesis, compare selective reassignment against the strongest preselected fixed policy with equal information, authority and review budget including reading. Count justified stops, false blocks, serious errors, qualified delivery and unknown outcomes separately. No gain on independently adjudicated unseen task families, or gains explained by extra review time, would weaken that hypothesis. This preview supplies no such behavioral evidence.
