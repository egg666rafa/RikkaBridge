# RikkaBridge

**让手机上的 RikkaHub 和电脑上的 Codex 共享用户确认过的记忆。** 手机上改了计划，电脑端下次遇到相关问题就能读到新版本。临时安排被误记时，可以查看来源、提出质疑，再由用户确认或回滚。

[Android 客户端](https://github.com/egg666rafa/rikkahub/tree/codex/rikkabridge) · [离线演示](demo.py) · [评测与断流截图](docs/evaluation.md) · [接入指南](docs/setup.md)

![Android 15 模拟器中的版本流转。手机变更交付计划，电脑标记待核实，用户回滚并保留原始来源。](docs/shared-memory.png)

上图是 Android 15 模拟器中的同一条测试记录。手机将交付计划改为 v2，电脑端脚本提出质疑生成 v3。用户回滚到 v1 的内容后，系统生成 v4，保留修改历史和内容来源。

## 先跑一次

使用 Python 3.12 和虚拟环境。安装依赖后，演示用临时 PowerContext 数据库模拟两个客户端，无需手机、API Key 或外部模型。

```sh
git clone https://github.com/egg666rafa/RikkaBridge.git
cd RikkaBridge
python -m venv .venv
# Windows PowerShell 使用 .venv\Scripts\Activate.ps1
source .venv/bin/activate
python -m pip install -r requirements.txt
python demo.py
```

```text
v1  Codex       先测模拟器
v2  RikkaHub    明天直接上真机
v3  Codex       待核实，不沿用旧值
    已拒绝旧页面提交的 v2 回滚请求
v4  RikkaHub    先测模拟器
    v4 保留内容来源 Codex，操作来源 RikkaHub
```

## 核心实现

| 实际问题 | 设计选择 | 源码入口 |
| --- | --- | --- |
| 用户改口，旧页面同时提交 | 按助手隔离主题。每次提交带预期版本，过期写入被拒。待核实和已撤销的值退出召回。 | [共享记忆服务](shared_mcp.py) · [并发测试](tests/test_shared_mcp.py) |
| 每次都要提醒电脑查记忆 | Codex 在提交消息时按主题和别名匹配。只读当前有效版本，最多带入两条完整记录。 | [UserPromptSubmit 钩子](codex_context.py) · [跨会话测试](tests/test_codex_context.py) |
| 换助手后想保留事实 | 预览并选择已确认的客观事实，写入前再次检查版本。保留来源，不覆盖目标助手已有记录。 | [作用域与迁移](assistant_store.py) · [迁移测试](tests/test_assistant_store.py) |
| 移动网络下回复中途断开 | 收到部分正文后保留内容，避免自动重复发送整轮请求。用户可从中断处生成续写草稿。 | [Android 改动说明](https://github.com/egg666rafa/rikkahub/blob/codex/rikkabridge/RIKKABRIDGE.md) · [流式处理](https://github.com/egg666rafa/rikkahub/blob/codex/rikkabridge/ai/src/main/java/me/rerere/ai/agent/AgentLoop.kt) |

## 验证

公开版在 Windows 上通过 **21 项 Python 测试和 5 项 Node.js 测试**。另有 41 个合成输入，用来比较关闭记忆、原网关和按预算组装上下文三种策略。评测同时保留漏召回与误触发案例。

```sh
python -m unittest discover -s tests -v
node --test recall.test.mjs
python experiments/memory_eval.py --details
```

Node.js 测试与离线回放使用 Node.js 24。Android 验收使用模拟器和测试数据，实际外出弱网表现仍需真机验证。[完整结果、失败样例与复现范围](docs/evaluation.md)

## 项目来源

- [RikkaHub 3.4.0](https://github.com/rikkahub/rikkahub/tree/3.4.0) 提供 Android 聊天、助手、MCP 连接和工具审批。客户端改动在[独立 fork](https://github.com/egg666rafa/rikkahub) 中发布，保留 AGPL-3.0 和上游署名。
- [PowerContext 1.6.2](https://github.com/oceanbase/powercontext) 提供本地存储、作用域、修订和检索能力，作为 Apache-2.0 依赖安装。
- 本仓库维护跨端共享规则、版本核对、上下文选择、接入适配和评测。项目由 egg666rafa 设计使用场景与验收标准，使用 Codex 辅助编码、测试及整理文档。
