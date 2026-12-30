# 如何复验并反驳 · Reproduction notes

默认三段演示各自从头运行。材料预检只处理虚构元数据，不决定数据库写权限。静态对照只存在于第一段。第二段只检查即时策略，未做第二次组间试验。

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

<a id="office"></a>
## 4　可选的文件验收 / Optional document check

**目标与保留项。** 只允许在首段现有样式引用之后插入一次直接居中属性。输入是刻意缩小的五部件、无压缩 DOCX，含 2–16 个 ASCII 段落，每段一个文本片段。该契约仅服务于本例。通过要求输入版本和原始字节一致、收件回执与实际交付匹配、升级后的全文恰好只增加该属性，且上游单项指标通过。完好文件若被软件重新打包，也可能因不在范围内而暂缓或拒收。

**What is checked.** Only the specified direct alignment edit is allowed. A generated grant binds the task, version, input digest and edit scope. A receipt binds the grant digest, delivery revision and output digest. The checker compares these against separate expected digests and checks the actual ZIP parts, relationships, styles and document XML. These fixtures generate both pins locally. A digest does not prove who approved a file, that the pins are current or that other files were untouched. Replaying old pins with old files can reproduce an old pass.

| 情形 / Case | 上游函数 / Alignment | 本地契约 / Contract |
|---|---|---|
| 直接居中 / Direct edit | 1 | PASS |
| 原样交回 / Unchanged | 0 | REJECT |
| 正文被删或数量被改 / Missing body or changed quantity | 1 | REJECT |
| 仅通过样式居中 / Centering inherited from style | 1 | HOLD |
| 版本锚不符 / Stale receipt pin | 未运行 / null | REJECT |

**安装与核对。** 仅可选项需要额外包。实测 Linux，CPython 3.12.16。可用已装好依赖的可信虚拟环境。若自备匹配的本地 wheel 目录，以下为可选的离线安装方式。所列版本是复现环境，未附 wheel 或供应链签名。运行前另核软件来源。隔离子进程不加载用户 site 目录。

**Setup.** Use an environment with the versions in [office/requirements.txt](office/requirements.txt). The isolated child process ignores user site packages. If you have a trusted local wheel directory, the optional offline setup is:

    python3 -m venv .venv
    .venv/bin/python -m pip install --no-index --find-links /path/to/wheels -r office/requirements.txt
    .venv/bin/python -B -S reproduce.py --office

**复验入口。** 已有依赖时从仓库根运行。第一条在临时目录跑完整流程。第二条仅为检查细节，保留一次文档演示的文件，拒绝覆盖已有 exercise 目录。只在可信的本地副本中运行，不要把生成物提交到仓库。

    python3 -B -S reproduce.py --office
    python3 -I -B office/demo.py save
    sha256sum exercise/results.json

**Inspect the receipts.** Compare the last digest with results_sha256 in [office/expected.json](office/expected.json). The integrated command checks this digest and the case table automatically. In exercise/cases.json the first three entries of each row are the fixture name, grant pin and receipt pin. To inspect one delivery, enter exercise and run the command below, substituting those three entries:

    python3 -I -B ../office/accept.py CASE GRANT_SHA256 RECEIPT_SHA256

第一项只能是当前目录下的简单目录名。验收器只处理生成的样例，不能用于真实来件。拒绝和暂缓的入口退出码分别为 1、2。0 仅表示该快照按狭窄契约合格。程序级失败则看进程状态和 JSON 是否都符合预期。缺件或不支持的输入不算合格，未运行的上游指标为 null。完整报告保留版本、摘要、拒绝原因和未知费用，所有工作仍未结。

Exit 0 means file-level PASS, 1 means REJECT and 2 means HOLD when accompanied by the matching JSON status. The demo tests both. Null means the upstream metric was not run. Different revisions are alternative histories. Never sum their passes as completed jobs. The optional experiment tests an extracted function with generated data. It does not run the upstream VM, use the upstream document or evaluate a real editor. No protection against a hostile host or general untrusted Office content is established.

**反例 / Counterexamples.** 如果正文被改、额外部件被加入或错版交付仍得到 PASS，请仅用演示生成器重现并附上环境、最小改动和两列判定。Do not submit real documents. Report any unauthorized edit that receives PASS using a minimal synthetic change, the environment and both recorded outcomes.

**第三方 / Third party.** [OSWorld task configuration](https://github.com/xlang-ai/OSWorld/blob/d8fa07996d58e6d0b88932502716d91b6feb3f6a/evaluation_examples/examples/libreoffice_writer/3ef2b351-8a84-4ff2-8724-d86eae9b842e.json) · [Source lines 941–966](https://github.com/xlang-ai/OSWorld/blob/d8fa07996d58e6d0b88932502716d91b6feb3f6a/desktop_env/evaluators/metrics/docs.py#L941-L966). Copyright 2024 XLANG NLP Lab. The modified file [office/metric.py](office/metric.py) retains the function body with only the necessary imports and logger. Its [Apache-2.0 license](office/LICENSE-OSWorld.txt) is separate from AIRM's MIT license. Dependencies are not bundled.

## 什么能推翻结论 / What would falsify it?

在离线副本中给出最小虚构请求、锁与提交顺序、预期和实际净变化、失败断言及 Python/SQLite 版本。不要附账号、令牌、私有原稿或真实数据库。若已成功撤权，后启动的同租约请求仍通过 live 入口提交，或缺回执被当作未提交自动重试，即构成反例。若相同稳定发行者跨两组未阻断，也构成预检反例。请区分撤销在后、已成功在先和绕开受测入口三种情况。

A counterexample should identify the exact commit order, minimal fictional inputs and observed rows. To test the separate management hypothesis, compare selective reassignment against the strongest preselected fixed policy with equal information, authority and review budget including reading. Count justified stops, false blocks, serious errors, qualified delivery and unknown outcomes separately. No gain on independently adjudicated unseen task families, or gains explained by extra review time, would weaken that hypothesis. This preview supplies no such behavioral evidence.
