# Hermes-forX

基于 [`NousResearch/hermes-agent`](https://github.com/NousResearch/hermes-agent) 构建的企业与中文场景增强发行版。主线严格保持**核心零差异**，所有 ForX 能力均通过官方插件、皮肤、构建期覆盖层与工作流承载，以支持零冲突持续同步上游。

## 内置增强能力

| 模块 / 插件 | 能力说明 | 位置 |
|---|---|---|
| **ForX 品牌与桌面入口** | Cupertino 三端浅色/深色皮肤、中文本地化补全、向导页（`/forx-guide`）、GitHub Releases 检查更新 | [`plugins/forx-brand/`](../../plugins/forx-brand/) · [`plugins/forx-desktop/`](../../plugins/forx-desktop/) |
| **New API / LatticeCode** | 多模型优先路由（`qwen3.8-27b-5090`）、免费层配额、桌面端账号登录/切换/注销 | [`plugins/model-providers/newapi/`](../../plugins/model-providers/newapi/) · [`plugins/forx-newapi-auth/`](../../plugins/forx-newapi-auth/) |
| **企业知识库** | 对话输入栏 `+` 旁数据集选择器、账号认证与多 Profile 隔离 | [`plugins/enterprise-kb/`](../../plugins/enterprise-kb/) |
| **PPT 创作台 (`forx-ppt`)** | 10 类版式、演示模式、图表/品牌套件、AI 配图、Chat 媒体预览与 PPTX/PDF 导出 | [`plugins/forx-ppt/`](../../plugins/forx-ppt/) |
| **社区发布中心 (`forx-publisher`)** | 对话式校验与发布插件/技能、`requires_forx` 兼容规范检查 | [`plugins/forx-publisher/`](../../plugins/forx-publisher/) |
| **上下文全景 (`forx-context`)** | 单会话上下文拆解、Token 成本统计、多会话总览热力图 | [`plugins/forx-context/`](../../plugins/forx-context/) |
| **论文对比 (`paper-compare`)** | 学术文献多篇阅读、结构化比对与离线本地工作台 | [`plugins/paper-compare/`](../../plugins/paper-compare/) |

## 快速使用

- **桌面端安装包**：在 [GitHub Releases](../../releases) 下载 Windows（`.exe` NSIS 安装器）或 macOS（`.dmg` / `.zip`），支持离线开箱启用 Cupertino 主题与内置插件，独立使用 `-forx` 数据目录。
- **CLI 启动器**：通过 [`scripts/forx/forx`](../../scripts/forx/forx)（Windows 为 [`scripts/forx/forx.cmd`](../../scripts/forx/forx.cmd)）启动，自动隔离 `FORX_HOME`（未指定时默认使用 `~/.forx` 或 `%LOCALAPPDATA%\forx`）。
- **本地开发与打包覆写**：
  ```bash
  node scripts/forx/rebrand.mjs apply   # 构建期注入 ForX 品牌与桌面插件（切勿提交修改后的 apps/desktop 与 web）
  node scripts/forx/rebrand.mjs check   # 校验工作区核心路径保持与上游一致
  ```

## 相关文档

- [发行说明](RELEASE_NOTES.md)
- [上游零差异同步实施方案](upstream-sync-implementation.md)
- [上游 GitHub Actions 禁用清单](upstream-workflows-disabled.md)
