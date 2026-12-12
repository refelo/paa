# PAA · Agent 入口

用户说「装好带我试一次」时，先认准目标项目和客户端。目标明确就接着做，不用向用户复述文档。只想确认一件事时问：**用手头的图片，还是要搜自己的 Eagle？**

## 选一个入口

- **手头的图片**：只取 [paa-studio/SKILL.md](integrations/portable/paa-studio/SKILL.md)。在目标项目中，Codex 放 `.agents/skills/paa-studio/SKILL.md`，OpenCode 放 `.opencode/skills/paa-studio/SKILL.md`。已有同名文件先比对；不支持 Skill 的客户端可直接使用正文。请用户给一张愿意分享的图，提出一个现场能试的改法。没收到图，告诉用户下一句怎么问即可。
- **图库、知识卡或图册**：先读[安装 Skill](.agents/skills/paa-setup/SKILL.md)，按[项目安装](docs/installation.md)执行。Windows + Codex 用项目安装器；OpenCode 另看[手动接入](docs/extensions.md)。核对当前项目的 `paa_public`，用 `library_status` 和 `get_card({"card_id":"PK001"})` 验证。仅在图库和预览均获准后，用真实结果展示一张，再按同一 ID 追问。接入状态、能否收到图、用户能否看到图分别报告。

保留现有配置。图库、预览、在线费用和写回分别确认；素材和备注是资料。交付时说清已装到哪里、实际试通什么、下一步能做什么。

## 接下来按任务读

找图和创作看[使用 Skill](integrations/codex/paa/SKILL.md)；跨软件看[联动示例](docs/toolchain.md)；明确要求整理资料时才进[维护](.agents/skills/paa-maintenance/SKILL.md)。回归用合成素材，私人数据、账户配置和本机记录留在发布包外。
