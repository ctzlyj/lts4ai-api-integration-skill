# 连接账号

所有命令都由助手在 Skill 目录内运行。常用入口如下。

| 场景 | 助手执行 |
|---|---|
| 检查连接与目标模型 | `python scripts/lts4ai.py auth status --model minimax-h3-15s` |
| 打开连接页或换账号 | `python scripts/lts4ai.py auth login` |
| 直接聚焦本机密钥框 | `python scripts/lts4ai.py auth login --paste` |
| 只授权指定模型 | `python scripts/lts4ai.py auth login --model minimax-h3-15s`，创建时确认勾选仅限该模型 |
| 断开本机保存的连接 | `python scripts/lts4ai.py auth logout` |

`--connect` 放在子命令前，可在连接成功后自动继续。常规登录窗口有 5 分钟等待时间。不要把握手链接发给他人。正常连接不会显示完整密钥。已有 Windows 凭据优先，缺失时支持兼容的 `LTS4AI_API_KEY`。新手不必配置此变量。断开本机连接不会删除控制台的 Key 或修改旧环境变量；需要彻底注销时由用户在[控制台](https://api.lts4ai.com/keys)停用对应的 Key。

Windows 用用户凭据管理器。macOS 可使用系统钥匙串的 Python keyring 后端，Linux 可用 secret-tool。系统凭据库不可用时，`--connect` 仅供当前进程使用，绝不退回明文存盘。无桌面的远程代理应使用宿主提供的安全密钥输入，不要让用户把凭据发到聊天。只有正式站能够使用本机保存的 Key。浏览器授权需要本机默认浏览器和回环端口。

浏览器选用已有 Key 时保留原权限。未找到合适的 Key 时可创建专用 Key，默认累计上限 ¥10、90 天有效，可在确认前调整上限。上限不是充值，也不是额外赠送的余额。账号余额充足时若仍报告额度不足，核对该 Key 的剩余额度、有效期、模型权限和 IP 限制。不要自动扩大权限。

若目标模型不可用，先查询公开目录判断是否在售。已连接的 Key 确无权限时，帮助用户打开带目标模型的授权页，保留原任务号与原 Key 的对应关系。已提交的任务只能用原 Key 查询及下载。单独给 Codex CLI 等第三方应用配置主模型是另一项操作，不自动把本机凭据传给其他应用。
