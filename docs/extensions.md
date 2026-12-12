# 接入其他 Agent，扩展自己的 PAA

先分清三件事。**Skill** 是给 Agent 的工作方法，能单独读。**MCP** 是让它调用检索、取图等程序的接口。**资料** 是你自己的图、备注和知识。拷贝一份 Skill 不会拷贝图库，换一个负责创作的模型也不必搬家。

## 只想要方法

在本仓库取 `integrations/portable/paa-studio/SKILL.md`。这是一个独立文件，正文可以直接交给能看图的模型。它使用当次提供的材料，不需要 PAA 服务。只想在一个项目里用时，把它放在对应位置：

| 客户端 | 目标项目内的相对位置 |
| --- | --- |
| Codex | `.agents/skills/paa-studio/SKILL.md` |
| OpenCode V2 | `.opencode/skills/paa-studio/SKILL.md` |

同一个项目同时用两个客户端，可以只放 `.agents/skills`，OpenCode V2 也将它列为兼容目录。同名文件已存在时先比较内容。独立 Skill 是仓库中的新方法稿，不在已发布的 v0.0.2 ZIP 内。若你是在旧安装中看到别人转发的指南，需要另取该文件。

**试用**：在项目中点名 `paa-studio`，附一张照片，问「如果丢掉这张图的色调，你最想保留哪一个关系？换成网页首屏还成立吗？」看它有没有指出具体位置、提出可以比较的改法。没有图片能力的客户端可以讨论文字描述，但不能验证画面。

## 已有公开实例，想让 OpenCode 也访问

这是按 [OpenCode V2 的 MCP 文档](https://opencode.ai/docs/mcp-servers)和本项目安装器整理的手动接线示例。它不是第二套安装器，也不是公开版 OpenCode 桌面验收记录。

1. 先按[安装指引](installation.md)在目标项目建立独立实例。Windows 公开安装器会写项目级 Codex 配置；如果只想体验方法，停在上一节即可。
2. 从**这个项目**的 `.codex/config.toml` 里核对 `mcp_servers.paa_public` 对应条目。只取该服务的启动命令、参数、工作目录与下列环境字段。解释器用安装器生成的那一个。示例里的 `YOUR_PROJECT`、`YOUR_RELEASE` 均要换成实际值。
3. 在同一项目的 `opencode.jsonc` 中合并下面的 **单个服务项**。保留其他配置，先解决同名服务冲突。项目路径留在自己机器上。

```json
{
  "mcp": {
    "servers": {
      "paa_public": {
        "type": "local",
        "command": [
          "C:/YOUR_PROJECT/.local/app/releases/YOUR_RELEASE/venv/Scripts/python.exe",
          "-I", "-X", "utf8", "-u", "-m", "paa", "serve"
        ],
        "cwd": "C:/YOUR_PROJECT",
        "environment": {
          "PAA_WORKSPACE": "C:/YOUR_PROJECT",
          "PAA_RELEASE": "YOUR_RELEASE",
          "PYTHONUTF8": "1",
          "PYTHONUNBUFFERED": "1"
        }
      }
    }
  }
}
```

`command` 数组的第一项对应原来的 command，其余各项对应 args。`PAA_RELEASE` 直接沿用原值。升级或回退后重新核对路径与版本；手动添加的接入也要手动撤下。安装器已经在 `.agents/skills/paa-public/` 放了配套 Skill，先检查客户端是否发现它。

**验收顺序**：在 OpenCode 的 `/mcps` 核对连接 → 让 Agent 用 `paa_public` 的 `library_status` 返回 workspace 和 runtime_version → 请求 `get_card` 读取 PK001 → 获准看图后展示一张 → 指着同一张追问。前两步成功不等于后面的图片已经可见。使用其他 MCP 客户端时，同样保持进程命令、工作目录和环境一致。

## 可以直接试的工具调用

以下是 MCP 工具的参数，不是 PowerShell 命令。可以请 Agent 代为调用。公开本机版的七个工具分工如下：

| 工具 | 什么时候用 |
| --- | --- |
| `library_status` | 核对实际项目、版本、资料状态和预览许可。 |
| `search_images` | 从指定图库找候选。文字条件先试 `metadata`，配置向量后再比较 `hybrid` 或 `vector`。 |
| `get_image` | 用一个 ID 或一组 ID 回到原图和完整上下文；批量时看每项错误。 |
| `search_cards` | 按问题找方法。默认关键词，语义检索另需配置。 |
| `get_card` | 读一张卡的正文、来源和适用条件。 |
| `get_user_reference` | 读取使用者主动维护的参考；没有这份资料也可以继续。 |
| `export_gallery` | 本机显式写出所选图和说明，详见[图册交付](gallery-delivery.md)。 |

**无图库测试**：调用 `get_card`。新装公开包的 PK001 讨论把参考关系放回当前条件；PK002 讲如何按编号接着讨论。

```json
{"card_id": "PK001"}
```

**已指定图库并允许预览**：调用 `search_images`，一次从「画面里有什么」和「当时写了什么」两头找。替换为自己实际用过的词。这里仅关闭 PAA 的在线检索调用，不代表承载对话的模型在本地运行。

```json
{
  "queries": [
    {"query": "窗边|窗前 人物 -插画", "route": "metadata", "limit": 8},
    {"query": "隔着", "route": "metadata", "limit": 8}
  ],
  "view": "sheet",
  "allow_online": false
}
```

后组跳过前组已返回的图；想比较两组有多少重合时请分开调用。搜图结果的 `metadata_match.missing` 表示哪些条件没有被文字覆盖。多组调用的实际路线看返回的 `queries` 各项，单组看 `effective_route`，同时读 `warnings`。

**按编号追问**：用 `get_image`，把下面的占位符换成对应展示编号的原始 ID。筛完重排时记录新旧编号映射。批量取图的响应会重新编号，回到原清单靠 ID，不能只用数组下标。

```json
{"asset_id": "替换为联系表第 2 张返回的 asset_id"}
```

## 从一个小适配开始

下面是给扩展作者的设计建议，不是已发布的插件接口。比如已有一个喜欢用的素材管理器，先让它只读返回一条候选，配合[接力单](../examples/brief.md)验证是否真的省事。再决定要不要写完整连接器。

| 想换的部分 | 先保住什么 | 最小检验 |
| --- | --- | --- |
| 图库或文件夹 | 来源名、稳定 ID、文件版本、预览、人工备注与作者出处 | 试一次改名、一次替换。取回旧 ID 时要么还是原图，要么明确报告改变。 |
| 视频笔记 | 作品标识、作者、原始时间基准、片段起止、个人注释 | 从一张静帧能返回正确的源素材位置；区分原作时间与二次剪辑时间。 |
| 实拍档案 | 场次、相机时间、原片与各个导出的对应、选片理由 | 同一张的多个版本能并排查看，又不会被误当多个独立样本。 |
| 检索模型 | 模型名、向量维度、编码方法、独立索引及费用范围 | 先用少量已知图验证文字和纯图两条路，换编码器时分开建索引。 |
| 创作客户端 | 工具清单、图片传递、编号和追问 | 模型能描述看见的局部，用户能看到图，重取后身份一致。 |
| 交付形式 | 图片来源、授权、编号和取舍理由 | 换成网页、看板或纸质分镜以后，仍能从一项找回依据。 |

最值得加的功能，往往是你已经手动做过几次、每次都卡在同一处的那一步。先记录一次「搜不到」「看不清」或「交接丢了编号」，再决定改搜索、展示还是交付。

**延伸阅读**：[OpenCode Skills](https://opencode.ai/docs/skills) · [Codex Skills](https://developers.openai.com/codex/skills) · [现成软件接力](toolchain.md) · [本机维护与测试](maintenance.md)。
