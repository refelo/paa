# PAA

Windows + Codex 项目级图片与知识参考工具。**v0.0.2 是开发预览，尚不适合无人值守生产使用。**

PAA 结合 Eagle 当前文字信息与可选 Voyage 图像向量召回候选，由 Agent 实际看图、读上下文并判断用途。没有向量时明确降级为关键词检索；不把相似度当作条件成立或个人偏好的证明。

## 命令安装

在你选定的项目目录打开 PowerShell，执行：

```powershell
Invoke-WebRequest 'https://github.com/refelo/paa/releases/download/v0.0.2/install.ps1' -OutFile "$env:TEMP\paa-install.ps1"
& "$env:TEMP\paa-install.ps1" -Project $PWD.Path
```

脚本会询问是否启用作者观点，并将结果保存在项目内。未答复不会启用；本版没有附带第三方观点卡。已有 Python 3.14 会被复用；缺少时可下载项目私有 Python，不改全局 PATH。

若本机策略不允许运行下载的脚本，请先查看脚本，并按你自己的设备策略允许这次执行；项目不会修改全局执行策略。

## 让 Agent 安装

把下面的请求交给 Codex：

> 请读取 https://github.com/refelo/paa 的 README 和安装指引，将固定版本 v0.0.2 安装到我指定的项目，使用项目级 MCP/Skill，保留已有配置。请先询问是否启用作者审美内容，图库和在线费用另外确认。

安装后在 Codex 打开并信任该项目，重新发现其项目配置。先让 Agent 用 paa_public 的 library_status 核对工作区。方法入口在已安装 Skill 的 references/INDEX.md。

## 数据与费用

- 图库必须明确指定；不会自动寻找其他 Eagle/PAA 实例。没有图库也能查询随包知识示例。
- 默认不分享图片预览、不调用付费 API、不构建向量、不连接云端。图库、预览、在线预算由你分别授权。
- 普通检索不写回；维护只通过 Eagle 官方 API 改 annotation，保留人工前文及其他字段。
- 程序、索引、凭据和恢复文件在项目 .local 下，原图片仍在你指定的 Eagle 图库。
- 本版提供两张项目原创示例，CC BY 4.0；它们不是摄影课程汇编或你的审美画像。

## 更新、卸载和恢复

按 [安装指引](docs/installation.md) 使用同一脚本的 install、uninstall、recover、rollback、status 操作。卸载默认撤销项目接入并保留数据；不会删除原图库或其他工具。你也可以直接让 Agent 卸载，它应使用同一入口。

## v0.0.2 新增

- 文字条件覆盖优先、`|` 并列写法与 `-词` 排除；保留离线降级和稳定 ID 保护。
- 联系表初筛、批量取大图和多组查询；选用前仍须实际看图与完整 context。
- 本机 `export_gallery` 导出内嵌图片的交互 HTML，含条件表、分组、编号链接、搜索、收藏与已拍勾选。[用法与写入边界](docs/gallery-delivery.md)。
- [通用拍摄策划与复盘](docs/shoot-planning.md)，不含个人器材、真实作品、课程或审美画像。
- 合并备注写前冲突、首次安装恢复、TOML 卸载、损坏索引降级、云端授权保留与 Host/Origin 等安全修复。

本版不移植私人实践档案、付费 rerank 或个人评测数据。现有自动安装入口仍是 Codex 项目级；其他 MCP 客户端可自行显式接入，但不宣称已完成 OpenCode 桌面安装验收。详见 [CHANGELOG](docs/changelog.md)。

## 开发验证

```powershell
python scripts/check_isolated_tests.py
python -m ruff check paa scripts tests
```

公开 CI 仅用合成素材。SDK 返回图像字节与实际桌面看图是不同证据，已完成的验收见 Release notes。云端部署、其他系统、本地大模型和全局安装不在这个预览版范围内。

软件和原创方法文档使用 [MIT](LICENSE)，原创知识示例使用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。范围与依赖说明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
