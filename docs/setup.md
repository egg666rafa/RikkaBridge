# 接入指南

先按[首页](../README.md)安装依赖。各入口都在仓库根目录运行。推荐先用 `python demo.py` 查看临时数据。下面的手动配置会在本地 `project-context/` 创建持久数据，目录已从 Git 排除。

## 按助手共享

```sh
python shared_mcp.py sample init
python shared_mcp.py sample change "交付计划" 0 "先在模拟器测试"
python shared_mcp.py sample read "交付计划"
python shared_mcp.py sample history "交付计划"
python shared_mcp.py sample bind-codex
```

首次新建的预期版本为 0。再次更改需传入当前版本号。绑定只选中该助手的共享作用域，私人事实与偏好不随之进入 Codex。切换助手时再次绑定。移除本机 `project-context/codex-shared-scope.txt` 可解除绑定。

### 接入 Codex

参考 [Codex Hooks](https://developers.openai.com/codex/hooks/) 把下例合并进用户级 `~/.codex/hooks.json`，或放在受信任项目的 `.codex/hooks.json` 中。替换两个绝对路径，保留原有配置。Windows 可以用正斜杠路径。命令只用 Python 标准库。

```json
{
  "hooks": {
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "\"/absolute/path/to/python\" -I -B -S -X utf8 \"/absolute/path/to/RikkaBridge/codex_context.py\"",
            "timeout": 2,
            "additionalContextLimit": 2000
          }
        ]
      }
    ]
  }
}
```

在 Codex 的 Hooks 设置或 CLI 的 `/hooks` 中审核并信任命令。试着输入「根据交付计划安排下一轮测试」。脚本从本机 SQLite 查询 PowerContext 1.6.2 当前有效版本，只将选中记录加入本轮模型请求。更新 PowerContext 前请重新运行测试。

主题按字面或已登记别名匹配，最多取两条，含说明合计不超过 1,200 字符。提示超过 4,096 字符或明确写「本轮忽略共享记忆」时跳过。用户级配置适用于本机各项目，若仅需在单个仓库使用，请选择项目级配置。

### 接入 RikkaHub

运行 `python shared_mcp.py sample serve` 启动默认只读服务。Windows 可在另一终端执行 `python shared_mcp.py sample pair`，在受信任客户端中导入剪贴板里的 MCP 配置，随后清空剪贴板。连接名为 `RikkaShared`，在对应会话中启用。Android 的版本卡、历史及回滚需要[改版客户端](https://github.com/egg666rafa/rikkahub/blob/codex/rikkabridge/RIKKABRIDGE.md)。

服务只监听 `127.0.0.1:18085`，该地址指向运行服务的电脑。Android 模拟器访问宿主机通常使用 `10.0.2.2`，真机需要单独的可信通道。不要把配对配置贴进对话、截图或仓库。

需要测试写入时，先在可信客户端对 `change_shared` 启用逐次审批，再将服务换成 `python shared_mcp.py sample serve --client-approval`。该模式信任客户端审批，持有同一配对凭据的其他客户端也有写权限。使用测试助手和模拟数据，结束后恢复只读。拒绝或版本冲突时应重新核对。

## 其他入口

- `python context.py serve` 启动独立的 RikkaContext 项目笔记服务，端口 18083。另一终端可执行 `python context.py save "【共用结论｜开发顺序|先做哪端】先在电脑上验证"` 和 `python context.py read`。普通项目笔记只用于项目内接续，标有共用结论的条目可以按主题召回。它与 RikkaShared 的版本库相互独立。
- `node --test recall.test.mjs` 使用模拟转发，无需凭据。可选网关 `node bridge.mjs` 读取环境变量 `DEEPSEEK_API_KEY`，将需要生成回答的请求发往 DeepSeek 官方接口，可能计费。演示、单元测试和默认评测均不依赖这个网关进程。
