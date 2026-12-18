# HandShake-Skill

当前版本：`2.2.0`

HandShake-Skill 用来让 Codex、Claude Code、Cursor、Gemini CLI、OpenCode 等 AI 编程工具在同一个项目里连续工作。它的核心很简单：在目标项目里维护一份面向 AI 的 `docs/codex/STATUS.md`，再用中文 `version/` 记录给用户看得懂的进度和版本变化。

## 多平台入口

| 平台 | 入口 |
| --- | --- |
| Codex | `handshake/` 根层镜像，用于 GitHub skill 安装 |
| Claude Code | `.claude-plugin/plugin.json` 或 standalone skill |
| Cursor | `.cursor-plugin/plugin.json` |
| Gemini CLI | `GEMINI.md` |
| OpenCode | `.opencode/INSTALL.md` |
| 通用 agent | `AGENTS.md` 与根层兼容 `SKILL.md` |

本仓库的权威 skill 包是 `skills/handshake/`，`handshake/` 是给 Codex 直接安装用的镜像。开发时先改 `skills/handshake/`，再运行：

```text
python scripts\sync_root_mirror.py
```

## 安装到 Codex

```text
python C:\Users\MAX2EB\.codex\skills\.system\skill-installer\scripts\install-skill-from-github.py --repo maxzrb/HandShake-Skill --path handshake
```

## Claude Code

在本仓库中测试插件：

```text
claude --plugin-dir .
```

插件调用名：

```text
/handshake-skill:handshake
```

安装为 standalone skill：

```text
python skills\handshake\scripts\install_claude_skill.py --dry-run
python skills\handshake\scripts\install_claude_skill.py --force
```

默认安装位置：

```text
%USERPROFILE%\.claude\skills\handshake
```

## Cursor / Gemini / OpenCode

Cursor plugin 元数据位于：

```text
.cursor-plugin\plugin.json
```

Gemini CLI 从 `GEMINI.md` 路由到：

```text
skills/handshake/SKILL.md
```

OpenCode 安装说明位于：

```text
.opencode\INSTALL.md
```

Claude/Cursor 插件共享 `hooks/session_start.py`。session-start hook 只注入轻量路由说明，接手时读取技能和项目指令，通过 `recall.py` 查看状态摘要。

## 初始化目标项目

预览将创建的文件：

```text
python skills\handshake\scripts\init_project_handoff.py F:\my-project --dry-run
```

创建缺失文件：

```text
python skills\handshake\scripts\init_project_handoff.py F:\my-project
```

初始化后，目标项目会包含：

```text
AGENTS.md
CLAUDE.md
docs/codex/INDEX.md
docs/codex/STATUS.md
version/工作进度.md
version/版本迭代记录.md
```

`docs/codex/STATUS.md` 是唯一面向 AI 的项目状态来源。`version/工作进度.md` 是中文用户进度记录，`version/版本迭代记录.md` 只在版本或发布状态变化时更新。

## 检查目标项目

```text
python skills\handshake\scripts\check_project_handoff.py F:\my-project
```

检查内容包括必需文件、`STATUS.md` 结构、时间戳日志和 Git 状态。

## 更新已安装的 HandShake

从官方仓库更新本机 Codex 和 Claude Code 安装：

```text
python skills\handshake\scripts\update_installed_skill.py --latest --all --force
```

从当前本地仓库预览或安装：

```text
python skills\handshake\scripts\update_installed_skill.py --source . --all --dry-run
python skills\handshake\scripts\update_installed_skill.py --source . --all --force
```

从下载的 GitHub zip 包更新：

```text
python skills\handshake\scripts\update_installed_skill.py --zip C:\Downloads\HandShake-Skill-main.zip --all --force
```

安装脚本会识别仓库根目录、`handshake/` 或 `skills/handshake/`，并验证目标确实是完整 HandShake skill 包，避免把根层兼容 `SKILL.md` 当成可安装包。

## 长项目接手和历史检索

在项目根目录运行。示例使用仓库内的脚本路径，安装后请换成所用技能目录里的 `scripts/recall.py`。旧项目无需迁移。

```text
python skills/handshake/scripts/recall.py .
python skills/handshake/scripts/recall.py . --probe "采购冻结还有效吗？"
python skills/handshake/scripts/recall.py . --probe "暂停采购" --anchor "东馆" --limit 2
python skills/handshake/scripts/recall.py . --search "解码器 超时" --limit 3
python skills/handshake/scripts/recall.py . --state
python skills/handshake/scripts/recall.py . --expand L42
python skills/handshake/scripts/recall.py . --budget 1200
```

上面的命令按需选用。Agent 先复用已有证据。仍有缺口时用 `--probe`，普通命中每条最多 245 字符，清单和编号查询优先保留完整表格。核对主体、时间、范围和结论，证据齐全就停止。命中正确章节但内容被截断时直接展开。若只搜到相似词或过期计划，由当前 Agent 把缺失概念改写成项目常用说法，保留原问题的约束，只补查一次。仍缺证据就说明缺口，完整清单按分页提示读完。

`--probe` 和 `--search` 都可用 `--anchor` 限定章节。锚点必须是已知文本，匹配会归一化大小写、全半角、空白和计量数字。包含锚点的标题优先，正文提及也可匹配。命令行只做本地检索，改写和补查判断由读取技能的 Agent 完成。仅运行一次命令不会自动调模型。

- 默认输出最多 2,400 个 Unicode 字符，含换行。启动时按栏目分配空间，展示当前状态、待办、阻塞等和最近两条记录。省略号表示有截断。自定义格式尽量识别中文标题、时间列表和日期标题，无法识别时查看首尾。
- 搜索范围仅为目标项目的 `docs/codex/STATUS.md`。可以直接提问。排序综合标题、词项稀有程度、同一行的证据、问题意图和时间，默认最多四条。命中不足时改用原文特征词、日期、函数名或路径。复制返回的 `L行号` 或 `L行号:字符偏移` 展开原文，按下一页提示继续。文件变化后重新搜索。
- 长期待办和规则可在带时间的日志中独占一行，例如 `- [OPEN] audit: 核对引用`，完成时追加 `- [DONE] audit: 引用已核对`。同一编号忽略大小写，按时间取新，同一时间取靠后的行，无日期的行只作初始值。`--state` 列出每个编号的最新状态，含已关闭项，按提示用 `--skip` 翻页。
- 进行中用 OPEN、PENDING、BLOCKED，暂停用 PAUSED。决定、边界、排除和等价映射分别用 PIN、BOUNDARY、EXCLUDE、EQUIVALENT，结束用 DONE、CANCELLED、SUPERSEDED。无需回填历史。旧日志中的 `[check?]` 只提示可能的缺口，同版本的后续结果可替代旧摘要中的待验收标题，有歧义时展开核对。
- 清单优先返回完整表格。出现 `n/total rows` 时，按 `--expand` 提示续读。行数只统计对应章节，不能据此断定项目只有这一张表。安装时请保留同目录的 `recall_index.py`。
- 命令用 Python 标准库在本机扫描 Markdown。字符预算限制返回给模型的文本，磁盘读取仍随文件长度增长。无需后台服务、向量模型或持久索引。不会上传内容、自动采集对话或删除历史。
- 更新快照时用新状态替换过时状态，保留未解决的问题和长期约束。标准日志可将一条完整 UTF-8 记录从标准输入传给 `--append`。首行用 `### YYYY-MM-DD HH:MM - agent`，正文简述变化、验证和下一步。相同记录重试不会重复追加。该选项不更新快照或中文进度，也不改写自定义布局。
- 设计参考 [dsh-memsearch 0.1.7](https://github.com/clouwer/dsh-memsearch) 的轻提示、按需回忆和防重复写入，保留 HandShake 的项目内单文件记录。

回归测试从仓库根目录的 `tmp/` 运行 `python -X utf8 -m unittest discover -s ../tests`。测试使用 `tests/data/` 中的输入与 `tests/ref/` 中的参考输出。

## 仓库结构

```text
skills/handshake/   # 权威开发包
handshake/          # Codex GitHub 安装镜像
.claude-plugin/     # Claude Code plugin manifest
.cursor-plugin/     # Cursor plugin manifest
hooks/              # plugin session-start hook
.codex/             # Codex 安装说明
.opencode/          # OpenCode 安装说明
scripts/            # 仓库维护脚本
```

## 发布前验证

```text
python scripts\sync_root_mirror.py --check
python C:\Users\MAX2EB\.codex\skills\.system\skill-creator\scripts\quick_validate.py skills\handshake
python C:\Users\MAX2EB\.codex\skills\.system\skill-creator\scripts\quick_validate.py handshake
python -m json.tool .claude-plugin\plugin.json
python -m json.tool .cursor-plugin\plugin.json
python -m json.tool hooks\hooks.json
python -m json.tool hooks\hooks-cursor.json
python -m py_compile skills\handshake\scripts\recall.py skills\handshake\scripts\init_project_handoff.py skills\handshake\scripts\check_project_handoff.py skills\handshake\scripts\install_claude_skill.py skills\handshake\scripts\update_installed_skill.py hooks\session_start.py
git diff --check
```
