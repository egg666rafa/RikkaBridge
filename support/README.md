# RikkaBridge Support 工作台

[交互回放](https://egg666rafa.github.io/RikkaBridge/) · [从报障开始](https://egg666rafa.github.io/RikkaBridge/#report) · [查看分流实验](https://egg666rafa.github.io/RikkaBridge/#triage) · [下载短片](../docs/support.mp4)

第一位用户说「第一次能返回，第二次调用卡住，需要新建会话」。坐席追问设备、版本和操作步骤，再把另一张能复现同一故障的工单关联到 DEV-3。研发只登记一次修复，客户分别反馈。下图是 Chrome 在临时数据库中跑完这两次回访后的界面。

![研发工作台显示一张已解决，一次退回，原始回访记录仍然可查](../docs/screens/outcomes.png)

[工单收件箱](evidence/desk.png) · [补充复现条件](../docs/screens/supplemented.png) · [等待验证](../docs/screens/followup.png) · [知识暂停引用](../docs/screens/reopened.png) · [手机端回访](evidence/outcomes-mobile.png)

## 在本机运行

在线页面直接读取仓库里的实验记录。需要新建工单、切换角色或查看实时同步时，在 Windows 上准备 PowerShell 7、Python 3.12（含 py 启动器）、uv、Node.js 24、Docker Desktop（Linux 容器）。浏览器测试使用本机 Chrome。从仓库根目录执行。

```powershell
cd support
.\run.ps1 Setup
.\run.ps1 Start
```

首次安装会下载锁定的依赖和 BGE 量化模型，启动 PostgreSQL 与 pgvector，建立 1,889 条标题的索引，写入模拟工单。默认使用本地诊断，无需模型密钥。浏览器打开 [127.0.0.1:18940](http://127.0.0.1:18940/)。数据库只监听本机 55439 端口，MCP 端点为 18941。

- **换角色**。另开一个 PowerShell，在本目录执行 `.\run.ps1 Open -Role support`。研发和审核分别用 `engineer` 和 `reviewer`。模拟区和个人区分离。
- **查看工具依据**。打开一张工单，点「4 次工具调用」。四项只读检查分别对应复现条件、相似报告、已审核知识和在办研发单。外部模型的建议最多用 6 轮和 18 次工具调用，坐席决定是否发送。[调用记录](evidence/trace.png) · [模型实现](desk/model.py)
- **检查连接**。服务运行时在另一个终端执行 `.\run.ps1 Check`。MCP 仅开放公开标题检索和模拟知识查询。[MCP 实现](desk/bridge.py)
- **停止**。服务终端按 Ctrl+C，再运行 `docker compose --env-file .local/db.env stop db`。本地配对信息、数据库配置和模型文件均留在本机。

## 复核数据与实现

完成 Setup 后可分别运行下列命令。默认使用已有的模型记录，浏览器测试用固定响应校验标题请求。它们都不会发起收费模型调用。

| 命令 | 检查内容 |
| --- | --- |
| `.\run.ps1 Verify` | 代码检查、14 项 Python 测试、前端构建、原始数据核对、10 组 Chrome 操作和公开演示。结果写入 `.local/verification.json`。 |
| `.\run.ps1 Replay` | 按发帖时间重做历史检索，重跑 16 个自编诊断场景的本地规则，并核对已保存的模型结果。 |
| `.\run.ps1 Benchmark` | 四轮交替测试逐单重建与复用索引，分别记录执行、排队及总耗时。结果写入 `.local/benchmark.json`。 |
| `.\.venv\Scripts\python.exe -m research.demo_data --check` | 复算网页展示的票数、历史标签、命中结果和每次诊断耗时。 |
| `node web/tests/showcase.mjs` | 单独检查静态演示的桌面和手机布局、检索、翻页、投票详情、图片与视频。 |

- **分流实验**。[公开快照](evidence/public.json.gz)保留 [RikkaHub Issues](https://github.com/rikkahub/rikkahub/issues) 的标题、编号和相关事件。使用发帖时的原始标题，候选只取当时已有有效标签的旧帖。主表中的 233 条由发帖者之外的账号在至少一分钟后首次标为缺陷或需求。比较同一批已保存的模型答复，复核输入只有处理过的标题。[运行逻辑](research/triage.py) · [原始投票](evidence/historical.json) · [模型结果](evidence/triage.json)
- **诊断建议**。另有 16 个自编开发场景，用于检查追问、答复和转研发。预期动作匹配数分别是[本地规则 16/16](evidence/local.json) 和 [DeepSeek 14/16](evidence/current.json)。这一组与公开标题的分类实验分开统计。
- **并发测试**。8 个客户端，单个本地诊断线程，进程内 HTTP，预热 BGE。两种实现各 64 张工单，核对结果和检索顺序后按最近秩计算 P95。公开数字来自[这次运行](evidence/benchmark.json)，本机复跑受设备和负载影响。[请求去重](desk/workflow.py) · [索引复用](desk/retrieval.py) · [压测](research/benchmark.py)
- **前端与流程**。[工单处理](web/src/Inbox.tsx) · [研发与知识库](web/src/Work.tsx) · [客户回执](web/src/Portal.tsx) · [状态与版本测试](tests/test_workflow.py) · [完整浏览器操作](web/tests/smoke.mjs)

工作台复用仓库根目录的 [context.py](../context.py) 处理 MCP 配对。保留仓库目录结构即可运行。
