# AIRM · Research Preview

**撤回一项职责后，已经连上的工具还能写吗？**  
**Can a connected tool still write after its assignment is withdrawn?**

**v0.1.0-alpha.2 candidate · AIRM [MIT](LICENSE) · OSWorld [Apache-2.0](office/LICENSE-OSWorld.txt) · NO HUMAN VALIDATION · 未经生产安全验证 / Not production-ready**

**项目与 AI 披露**　AlanSu 提出研究问题并指导项目。生成式 AI 协助编写代码、测试和文档。模型参与复核，主助手对原版做过独立解压复验。没有据此认定人类已逐件审查。演示只用虚构请求和真实的本地 SQLite 写入，运行时不调用 AI。没有真人实验、同行评审或机构背书。

**Credits & AI disclosure**　AlanSu framed the research question and directed the project. Generative AI assisted with code, tests and documentation. Models helped review the work. The coordinating assistant independently replayed the previous version on a clean extraction. These checks do not establish file-by-file human review. The demo uses synthetic requests and real local SQLite writes without calling a model. No human trial, peer review or institutional endorsement is claimed.

## 先看一个例子

你请一名助手给文具柜写标签草稿，后来撤回了这项职责。助手手里的旧票还没到期。只看票面，工具会继续写。每次写入前在同一笔事务内查最新授权，工具就能挡住撤权成功之后的请求。另有一种情况更容易误判：撤权请求本身失败，旧票依然有效。

AIRM 研究个人怎样分配、监督和收回 AI 助手的职责。人力资源管理中的岗位配置在这里带来一个可检验的问题：**谁现在有权完成哪项工作，谁能核实它是否完成？** 本例把授权、内容质量、执行结果和人类验收分开记录。人保留最终决定权。这里没有让模型或真人做任务。

## 一分钟复现 · Quick start

在解压后的目录运行。建议 Linux、Python 3.11 以上，含标准库 SQLite。实测 Linux / CPython 3.12.16 / SQLite 3.55.0。需要可写临时目录和启动本地子进程的权限。无需联网、令牌、安装包或业务文件。

```sh
sha256sum -c SHA256SUMS
python3 -B -S reproduce.py
```

**怎样读结果**　同一条虚构轨迹有 21 个机会，每组实际调用 17 次。静态策略写入 9 条，其中 2 条已撤权。即时复查写入 7 条，已撤权写入为 0。两组各 5 次内容合格且得到回执。第 12 和 14 步的具体新增行会直接打印。进程演示还会显示：同样的断联，e 没写入，f 已提交。先对账，别自动重试。

**别把几个数字混在一起。** 21 个位置来自同一条预排轨迹。20 个进程检查点和 33 个单元测试都属于程序校验。没有抽取独立人群、模型或真实事件。没有足够的独立自然任务和人工核验数据，无法据此判断岗位匹配、节省人时或组织绩效。实验没有建立操作系统隔离，不能授予生产写权限。

## English

A person delegates a duty, then withdraws it while a tool is still connected. Work design motivates separating authority, actual execution, correctness and human acceptance. This preview tests a narrow engineering prediction. It does not evaluate a human, an AI model or an organization.

Run both commands above from the extracted directory. Linux with Python 3.11+, SQLite, local subprocesses and writable temporary storage is recommended. Tested on Linux with CPython 3.12.16 and SQLite 3.55.0. No accounts, external packages or network access are required. The first command checks the files against the bundled list. Verify the archive digest separately with a trusted source.

In one fixed trajectory replayed under both policies, an unexpired static lease permits two writes after revocation. Rechecking the committed revocation flag blocks both. Each arm still has five authorized, correct writes with acknowledgments. A failed revocation leaves the old permission active. Two identical disconnects hide different database states. Read the store before retrying. The three processes share a user identity. This is not an OS sandbox. Human supervision, independent natural cases, real operating costs and deployment safety remain unvalidated.

[方法、原始轨迹、复算与反例 · Methods, traces and counterexamples](METHODS.md)  
[逐项轨迹 · Paired trace](lab/expected.json) · [进程事件 · Process results](lab/transport.json)

## 可选实验 · Center the heading, keep the order intact

你请助手只把文具计划的标题居中。交回来的文件标题确实居中了，正文却把 12 本改成 21 本。OSWorld 的首段对齐函数返回 1，AIRM 按编辑授权拒收。上游检查的是一个格式属性。我们另加的保真要求是正文、样式、文档结构和关系都不能跟着改。

An assistant centers a heading but changes an order from 12 notebooks to 21. The OSWorld alignment function returns 1. Our stricter editing contract rejects the change. Both observations are recorded. Passing a file check still leaves human acceptance unknown.

在已具备[可选依赖](office/requirements.txt)的 Linux 环境中运行下行，会先复现原有检查，再核对 27 个合成文件变体。默认路径仍只用标准库。运行时不下载或安装任何东西。

With the optional packages already available in a Linux environment, run the command below. It checks the original demonstrations first. No Office installation or model is used.

    python3 -B -S reproduce.py --office

[结果清单 / Expected cases](office/expected.json) · [复算与边界 / Method and limits](METHODS.md#office)

**2 PASS / 18 REJECT / 7 HOLD** 是同一合成任务的替代情形，不是 27 个独立样本。没有运行 OSWorld 完整任务、真实桌面应用或 AI，也没有检验真人或组织收益。只处理演示文件，请勿输入实际文档。

These are 27 variants of one synthetic task. No full benchmark episode, desktop application, model trial, human study or organizational benefit was evaluated. Use generated fixtures only.

## 许可 · License

Copyright (c) 2026 AlanSu

[MIT](LICENSE) 覆盖 AIRM 自有代码、自有文档和合成示例，包括商业复用，限于 AlanSu 有权许可的部分。复制全部或实质部分时，请保留版权及许可声明。不对事实或不受版权保护的材料主张独占权，也不假定纯 AI 生成内容当然享有版权。

The [MIT License](LICENSE) covers AIRM’s own code, its documentation and synthetic examples, including commercial reuse, to the extent AlanSu holds the relevant rights. Keep the copyright and permission notices in all copies or substantial portions. No exclusive rights are claimed over facts or unprotectable material. Copyright in purely AI-generated material is not presumed.


**第三方例外 / Third-party exception**　[office/metric.py](office/metric.py) 源自 OSWorld，保留原版权与修改说明，单独适用 [Apache-2.0](office/LICENSE-OSWorld.txt)，不按 MIT 重新许可。Copyright 2024 XLANG NLP Lab. This extracted OSWorld file remains under Apache-2.0 and is excluded from the MIT grant. External dependencies retain their own licenses.
