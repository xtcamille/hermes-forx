# Hermes-forX 上游同步实施方案（核心零差异）

| 项目 | 内容 |
|---|---|
| 文档版本 | v1.8 |
| 日期 | 2026-12-28 |
| 状态 | Phase 0–5 完成，`ForX Sync Verify` 与 `ForX Release Desktop`（`forx-v2.0.0-alpha.5`）已在 GitHub Runner 跑通并出包；已完成首轮追新演练（`44177ae08f..c7440ec175`，+3,017 提交，8.79s / 0 冲突 / KPI=0）；现进入 Phase 6 内测双跑验收 |
| 适用范围 | `xtcamille/hermes-forx` `main`（`d6993110b3`）← `NousResearch/hermes-agent` `main`（当前 `forx-v2` 基线已追新至 `c7440ec175`，2026-12-28） |
| 数据基线 | 分叉点 `0f02b4d434`（2026-09-21）；fork 独有 135 提交；上游新增 54,233 提交（上游总计 93,784）；干跑合并 405 冲突 |
| 维护者 | ForX 维护者（本文档以 `forx-v2` 分支追踪副本为权威版本，变更记录见 §12.D） |

---

## 0. 一页摘要

**问题。** hermes-forx 自 2026-09-21 分叉后，上游以约 750 提交/天的速度演进了三个月（+54,233 提交），期间完成了四次结构性重写（会话存储、桌面 onboarding、文档站点、包管理器）。`git merge-tree` 干跑显示一次直接合并会产生 **405 个冲突路径**，其中 383 个落在自定义提交改过的文件上；但自定义改动本身很小（核心文件多为几十行），冲突的真正原因是**上游把这些文件重写了**，不是 ForX 改得太多。

**方案。** 核心零差异：让 `main` 与 `upstream/main` 在核心路径上完全一致，所有 ForX 差异只存在于四类载体——**插件 / 皮肤 / 构建期覆盖层 / 登记制小补丁**。目标状态是 `git merge --ff-only upstream/main` 永远成功。

**预期结果。**

- 一次性投入约 2–3 周日历时间（含 1–2 周并行双跑）；
- 之后每次同步为分钟级；
- 功能：A 类（15 组）可保证等价；B 类（7 组）由上游原生能力替代或走上游 PR；C 类（6 组）需要维护者做明确取舍（§6.3）。

**切换门槛。** 功能矩阵每项有终态 + 全部测试绿 + 并行双跑 1–2 周无回退（§9、§11）。

---

## 1. 现状与根因

### 1.1 分叉现状

| 指标 | 数值 |
|---|---|
| 分叉点（merge-base） | `0f02b4d434` · 2026-09-21 · `chore(catalog): release oc-free-provider v3.0.0` |
| fork 独有提交 | 135（131 非合并 + 4 PR 合并） |
| 其中 ForX 自定义 | 117（作者 CamilleZxt / camille）+ 4（brqs，paper-compare） |
| 其中 cherry-pick 上游修复（保留作者） | 14 |
| 上游新增提交（截至 2026-12-21 `44177ae08f`） | 54,233（上游总计 93,784） |
| fork 侧改动文件 | 1,030 |
| 上游侧改动文件 | 30,019 |
| 两侧都改（冲突候选） | 744 |
| 仅 fork 改动（上游未碰） | 286 |

### 1.2 干跑合并的冲突结构

命令：`git merge-tree --write-tree --name-only forx/main upstream/main`（git ≥ 2.38）。

| 类型 | 数量 | 含义 | 处理难度 |
|---|---|---|---|
| content | 273 | 同一文件两侧都改 | 高：上游多为重写（见 §1.4） |
| modify/delete | 110 | 一侧删除、另一侧修改 | 高：22 个为 fork 删除的上游 workflow，其余 88 个为**上游删除/迁移了 fork 改过的文件** |
| add/add | 21 | 两侧新增同名文件、内容不同 | 中：fork 的"改写式回港"撞上上游演进版 |
| file location | 2 | fork 新增文件位于上游已重命名的目录 | 低：移动到新目录 |

按目录：`apps` 191（几乎全是 `apps/desktop`）、`website` 59、`hermes_cli` 33、`tests` 25、`.github` 22、`agent` 17、`web` 9、`cron` 9、`tools` 7、`tui_gateway` 7、`ui-tui` 5、其余 9。

### 1.3 上游结构性变更（导致 modify/delete 与大面积 content 冲突）

| 日期 | 上游变更 | 被波及的 fork 自定义 |
|---|---|---|
| 2026-09-18 | 删除 `apps/desktop/electron/update-remote.ts` | GitHub Releases 自动更新（6616a030f1 等） |
| 2026-09-28 | 删除开场动画 `apps/desktop/src/components/intro-reveal/*`（#126139） | 开场 logo/描述（1711e411d8、4d0180444e） |
| 2026-10-07 | 删除旧 onboarding 链 `onboarding-chat/*`、`store/onboarding-script.ts` | onboarding 页知识库登录（ee946bbab3）、微信扫码向导（54197d80cc） |
| 2026-10-16 | `gateway/platforms/weixin.py` 迁入内置平台插件 | 微信适配器品牌改动 |
| 2026-10-28 | 文档站 Docusaurus → Fumadocs + Next.js；11-09 删除旧 skills/plugins hub 页 | 整个 `website/`（2cc2bc87e8、66dd05bb83、78384ce676 …） |
| 2026-11-05 | 删除旧会话存储 `hermes_state_fts/messages/search/sessions.py` → `persistence/` 包 | 回港 02a56ad040、1fce5e3617 |
| 2026-11-05 | npm → pnpm workspaces（根 `package-lock.json` 删除） | 版本号 bump 系列、a625231782 |
| 2026-11-09 | 删除 Bot Mode 内嵌 Skills Hub 选择器 | 技能一键安装（949ac5960f） |
| 2026-11-30 | Bot Mode 从 `tools/` 迁至 `bots/` | 回港 ece51c6ee4 等 |

### 1.4 根因

1. **自定义寄生在核心热区。** 认证（`hermes_cli/auth.py` fork +48/-13，上游 +612/-499）、插件 CLI（`plugins_cmd.py` fork +138/-16，上游 +618/-1592）、桌面主进程（`electron/main.ts` fork +434/-93，上游 +6066/-7245）——改动不大，但所在文件已被上游整体重写。
2. **回港方式制造了第二套实现。** 2026-12-04 的 9 个"回港"提交由 Codex 改写并重置作者，与上游后续演进形成 add/add（`agent/prompt_cache_clock.py` fork 55 行 vs 上游 762 行）。
3. **部分功能已被上游原生实现取代而不自知。** 批量升级/卸载（e52aa04d5c）↔ 上游 `hermes plugins update-all/remove/check-updates`；技能 deep link 安装（949ac5960f）↔ 上游 `store/skill-deeplink-install.ts`；cron 收件箱（053077dfeb）↔ 上游 `cron/inbox.py`。

---

## 2. 目标、非目标与成功标准

### 2.1 目标

- G1 `main` 可 `git merge --ff-only upstream/main`，同步不再产生冲突。
- G2 全部现存 ForX 功能在新基线上可用（等价或经维护者确认的替代形态）。
- G3 同步流程可自动化、可审计、可回滚。

### 2.2 非目标

- 不在迁移中新增功能、不改产品定位、不重写 ForX 插件内部实现。
- 不追求"与上游零差异"本身——差异允许存在于白名单载体。
- 不维护上游 CI workflow 的可用性（fork 内禁用即可）。

### 2.3 成功标准（可度量）

| 编号 | 标准 | 度量方式 |
|---|---|---|
| S1 | 零冲突快进 | `git merge --ff-only upstream/main` 成功 |
| S2 | 核心差异 ≤ 10 个文件 | §12.A 的白名单过滤命令输出行数 |
| S3 | 功能矩阵全覆盖 | §6 每项状态 ∈ {已迁移-测试绿, 已被上游替代-已验证, 登记补丁, 维护者确认删除} |
| S4 | 测试全绿 | `scripts/run_tests.sh`；`apps/desktop` vitest；ForX 四插件测试；双 `HERMES_HOME` A→B→A |
| S5 | 双跑无回退 | §9.4 验收清单在 1–2 周内全部通过 |

---

## 3. 原则

1. **核心零差异。** 白名单（§4.1）之外不提交任何与上游不同的内容；需要改核心时先问"有没有官方扩展点"，再问"能不能提 PR"，最后才是登记补丁。
2. **走契约不走路径。** 上游对插件 ABC / hooks / 皮肤 / 桌面插件 SDK 有事实上的兼容承诺（自己有 39 个 provider、5 个 auth provider、4 个桌面插件在用）；"Internal paths are not API"是上游明文。只 import 扩展点暴露的符号。
3. **回港只许 `cherry-pick -x`。** 不改内容、不重置作者、不让 AI"重新实现"上游提交——patch-id 不变，下次 rebase 自动丢弃已上游化的提交。
4. **保留补丁登记制，上限 5 条。** 每条补丁必须有：原因、测试、上游 PR 链接、退出条件。超过 5 条视为方案失败，须回头扩展点化。
5. **每项功能有验收。** 没有验收项的功能不进矩阵；矩阵没终态不切换。
6. **旧 main 持续发版。** 迁移在 `forx-v2` 分支进行，切换前用户无感知。
7. **长期追新护栏。** 业务功能全部留在插件层，禁止绕过 `hermes_cli/data/plugin_api.json` 与 `@hermes/plugin-sdk` 私有导入（由 `plugin_validate_private_imports.py` 守卫）；开箱激活与环境默认优先走上游原生机制（构建期覆盖层注入、`default_plugins`、`HERMES_BUNDLE_ENV_JSON`），并将覆盖层 `apply`/`check` 与桌面构建纳入每周同步验证 CI。

---

## 4. 载体与边界

### 4.1 允许差异存在的路径白名单

| 路径 | 载体 | 承载内容 |
|---|---|---|
| `plugins/forx-ppt/`、`plugins/forx-publisher/`、`plugins/forx-context/`、`plugins/paper-compare/` | Python + 桌面插件 | 四个 ForX 插件（原样迁移） |
| `plugins/model-providers/newapi/` | Python 插件 | New API / LatticeCode 推理端点、免费层、模型目录与优先级 |
| `plugins/enterprise-kb/` | Python 插件 + 桌面路由 | 企业知识库（RAGFlow）登录、数据集选择、`enterprise_kb` 工具集、RPC |
| `plugins/forx-brand/` | Python 插件 | cupertino 皮肤 YAML 的安装与默认值 |
| `plugins/forx-desktop/`（待建，或由覆盖层从各插件 `desktop/plugin.js` 注入 `apps/desktop/src/plugins/`） | 桌面插件 | Cupertino 桌面主题（`THEMES_AREA`）、zh 全局/局部语言包、向导页、更新检查面板、PPT 媒体渲染（知识库选择器与 New API 账号入口已分别置于 `plugins/enterprise-kb/desktop/` 与 `plugins/model-providers/newapi/desktop/`） |
| `plugins/forx-newapi-auth/`（一级路由壳，或上游 PR 合入前的过渡载体） | Dashboard API | 将 New API 登录/注销/状态路由挂载到 `/api/plugins/newapi-provider/auth/*`（因上游 `web_server_dashboard.py` 不扫描 `plugins/model-providers/*`） |
| `plugin-catalog/forx-*.yaml`、`plugin-catalog/paper-compare.yaml` | in-tree 目录条目 | forx-ppt / forx-publisher / forx-context / forx-latex / paper-compare 条目 |
| `branding/forx/` | 资源 + 配置 | 皮肤 YAML、图标、`rebrand.json` |
| `scripts/forx/` | 脚本 | `rebrand.mjs`（构建期覆盖层）、`forx` 启动器、验收脚本 |
| `.github/workflows/forx-*.yml` | CI | 发布、冲突雷达、同步验证 |
| `docs/forx/` | 文档 | 本方案及后续文档 |
| `tests/plugins/test_forx_*.py`、`tests/plugins/test_paper_compare_*.py`、`tests/plugins/test_newapi_provider_plugin.py`、`tests/plugins/test_enterprise_kb_plugin.py` | 测试 | 插件测试（上游约定：插件测试放 `tests/plugins/`，文件名唯一即无冲突） |
| `tests/forx/` | 测试 | ForX 自有脚本（启动器、品牌覆盖层）的测试 |

### 4.2 禁区（不得与上游有差异）

`agent/`、`hermes_cli/`、`gateway/`、`tools/`、`cron/`、`tui_gateway/`、`bots/`、`persistence/`、`apps/desktop/src/**`（白名单子目录除外）、`apps/desktop/electron/**`、`web/`、`ui-tui/`、`pyproject.toml`、`package.json`、`pnpm-lock.yaml`、`README*.md`、`.github/workflows/*`（非 `forx-` 前缀）。

### 4.3 登记补丁模板

```markdown
### PATCH-NN：<标题>
- 原因：<为什么没有扩展点可用；已核实的替代方案>
- 影响文件：<路径>
- 测试：<断言行为的测试>
- 上游 PR：<链接，无则写"待提">
- 退出条件：<PR 合并 / 上游提供 X 扩展点>
```

---

## 5. 上游扩展点核实清单

状态说明：✅ 已核实（2026-12-21 对 `upstream/main` `44177ae08f`）· ⚠️ 待核实（核实命令见 §12.C）· ❌ 无此能力

| 扩展点 | 用途 | 状态 | 证据 |
|---|---|---|---|
| `plugins/model-providers/<name>/` | 推理 provider | ✅ | 上游 39 个同类（`ai-gateway`、`qwen-oauth`、`custom`…）；注意其 `dashboard/plugin_api.py` 不会被 `web_server_dashboard.py` 自动扫描 |
| `plugins/dashboard_auth/<name>/` + `hermes_cli/dashboard_auth/registry.py` | 登录/会话 provider | ✅ | 上游 `basic`、`drain`、`nous`、`self_hosted`、`session_token` |
| 皮肤 `hermes_cli/skin_engine.py`，`<home>/skins/*.yaml` | 一份 YAML 同时着色 CLI/TUI/桌面；含 `branding.agent_name/welcome/goodbye/help_header` | ✅ | `skills/.../references/themes.md` |
| 桌面插件 SDK `@hermes/plugin-sdk`（`apps/desktop/src/sdk/`） | panes、statusbar、titlebar、routes 整页、侧栏导航、命令面板、快捷键、transcript 指令、themes、i18n | ✅ | `skills/.../references/desktop-plugins.md`；上游内置 `hello-runtime`、`hermes-bots`、`kanban`、`radio` |
| `COMPOSER_AREAS`（`top`、`leading`、`actions`、`bottom`、`underside`、`middleware` 等 11 个区） | composer 上方横幅、`+` 旁前导控件、发送旁工具栏、发送中间件，带 `useComposerSession` | ✅ | `apps/desktop/src/app/chat/composer/contrib.ts`、`apps/desktop/src/sdk/index.ts`（`enterprise-kb` 已用 `COMPOSER_AREAS.leading`） |
| `TOOL_MEDIA_RENDERER_AREA` | 插件自定义自己工具产出的 `MEDIA:` 文件渲染 | ✅ | `apps/desktop/src/sdk/areas.ts`（对应 forx-ppt 预览读取 76f18c396b） |
| `CHAT_OVERLAY_AREA`、`KANBAN_CARD_AREAS` | 聊天覆盖层、看板卡片徽标 | ✅ | 同上 |
| `ctx.i18n.register` 与 `ctx.i18n.registerAppLocale`（`host.i18n.registerAppLocale`） | 插件局部语言包 + 整端 UI 语言包扩展 | ✅ | `apps/desktop/src/sdk/i18n.ts`、`sdk/index.ts`（全局 zh 补全用 `registerAppLocale`，插件文案用 `ctx.i18n.register`） |
| `hermes plugins install / update / update-all / remove / check-updates / adopt` | 插件管理 CLI | ✅ | `hermes_cli/plugins_cmd.py` |
| 技能 deep link 安装 | 一键安装技能 | ✅ | `apps/desktop/src/store/skill-deeplink-install.ts` |
| cron 收件箱 | `cron/inbox.py` | ✅ | 上游 2026-11-30 仍在演进 |
| 桌面更新器 `apps/desktop/electron/app-updater.ts` + `apps/desktop/update-feed.cjs` | 应用更新 | ✅ | feed 基址由**构建期 CI 变量** `CLOUDFLARE_R2_PUBLIC_URL` 写入 `app-update.yml`；布局 `releases/darwin/<channel>/<channel>-mac.yml`（单一 origin，无镜像回退） |
| 首次运行流程 `apps/desktop/src/components/onboarding/first-run/*` | 首启向导 | ⚠️ 部分 | 核心驱动的对话式 onboarding（`onboarding.start` RPC；`$setupGuideOnboarding` 随"重构界面"开关）；插件可贡献面板（`adoptContributedPanes`），**不可贡献 onboarding 步骤** |
| `sdk/composer.ts` → `composerHost` | 读/写 composer 草稿、插入文本、代为发送 | ✅ | `getDraft/setDraft/insertText/send`（工具栏与 `+` 旁控件槽由 `COMPOSER_AREAS.leading/actions` 提供） |
| 插件安装钩子 | ForX SDK/引擎版本校验 | ❌ 无 pre-install | `hermes_cli/plugins.py` 60 个 `register_*` 钩子中无安装钩子；相关可用：`register_catalog`、`register_skill_catalog`、`register_plugin_override_policy`、`register_hook`（通用） |
| 后端 locale 钩子 `register_locale` / `register_locale_dir` / `register_declared_locales` | 插件自带 CLI/Web 语言包 | ✅ | `hermes_cli/plugins.py` |
| 桌面端插件卸载 `apps/desktop/src/app/capabilities/plugins/plugin-uninstall.ts` | 卸载 UI | ✅ | `runAgentPluginUninstall` |
| cron 收件箱 UI | 收件箱列表 / 未读 | ✅ | `gateway/session_inbox.py` 列表与标记已读 RPC，所有客户端共享；桌面 cron 编辑器有 `catch-up-field.tsx`（错过策略）与 `run-control`（停止） |
| 捆绑插件发现与默认激活 | `plugins/` 内建插件开箱生效 | ⚠️ 有约束 | `hermes_cli/plugins_discovery.py` 对 `kind: standalone`（即使 `source=="bundled"`）要求 `plugins.enabled` opt-in；`apps/desktop` 仅随包自动加载 `apps/desktop/src/plugins/*/plugin.{js,ts,tsx}`（不扫仓库 `plugins/*/desktop/plugin.js`）；后端 `web_server_dashboard.py` 仅自动挂载一级 `bundled` 目录插件的 `plugin_api.py`（不扫 `model-providers/*`）。已定稿走**构建期随包离线注入 + 本地初始化启用**，不依赖首启联网 `default_plugins` |
| 构建期环境注入 `apps/desktop/scripts/bundle-env.mjs` | 桌面端非秘密默认环境变量（数据目录隔离等） | ✅ | 支持 `HERMES_BUNDLE_ENV_JSON` 注入 `HERMES_HOME`、`HERMES_DATA_DIR_SUFFIX`、`HERMES_DESKTOP_USER_DATA_DIR` 等，无需修改 `hermes_constants.py` |
| 插件目录源 URL | 指向 ForX 目录站 | ❌ 硬编码 `LIVE_CATALOG_URLS` + 域名白名单 | `hermes_cli/plugin_catalog.py` |
| Web 仪表盘插件系统 | `web/` 页面扩展 | ❌（预期无） | — |

---

## 6. 功能清单矩阵

135 个提交归并为 28 个功能组。列说明：**载体**=差异存放位置；**验收**=切换前必须通过的检查；**状态**=当前进展。

### 6.1 A 类：零差异可实现（15 组）

| 编号 | 功能 | 涉及提交 | 载体 | 验收 | 状态 |
|---|---|---|---|---|---|
| A1 | forx-ppt：PPT 工作台（10 布局、演示模式、图表、品牌套件、AI 配图、导出） | 860fe5092e 0b92e7fbe4 53b7fde363 b294783cdc 262d564102 97deac5b90 d85db39fa6 47340c2205 1a79596113 2cfce5a96f f70b8f2684 5c68f183d1 fe32b7a6b4 f0a2e3a587 4342ed4d72 4504476fb6 8f55572706 8d8c0e97e3 8bbc40fa5c | `plugins/forx-ppt/` | 插件测试全绿；桌面面板可打开；导出 pptx/pdf 成功 | **已迁移-测试绿**（2/2；桌面面板待 Phase 4 双跑） |
| A2 | forx-publisher：对话式插件/技能发布器 + 桌面向导 | 94f4918af1 9ca36504a1 edbb2eb811 cfa833801c fd54ee04bd bcfc07b1aa 0d75d8c3a2 | `plugins/forx-publisher/` | 发布一个测试插件到目录成功 | **已迁移-测试绿**（14/14） |
| A3 | forx-context：上下文检查/可视化、New API 模型统计 | 05ed8d085d cb9261032d | `plugins/forx-context/` | 面板渲染；统计读取 | **已迁移-测试绿**（6/6，已改用上游存储接口） |
| A4 | paper-compare：论文对比工作台 | 4e32847e70 86be2e2962 4c319f06b2 3d1b887883 154e76b9ae | `plugins/paper-compare/` | 插件测试全绿 | **已迁移-测试绿**（6/6；Phase 2 注册 provider 后解除阻塞） |
| A5 | ForX 插件目录条目 + 目录同步 CI | 33b728ef98 e4418f8064 6e6c71ad51 85582662bb da7269f777 0afd6b37e8 | `plugin-catalog/forx-*.yaml`、`forx-publisher`（`.github/workflows/` 已设同步/校验工作流） | `hermes plugins list` 显示条目；CI 同步成功 | **已迁移**（目录 YAML 与 publisher 已就位，待 runner 验证） |
| A6 | New API / LatticeCode 推理 provider：免费层、多模型选择、qwen3.8-27b-5090 优先 | df2924e10f、f9d81da71c(部分)、7ed2295f49(部分) | `plugins/model-providers/newapi/` | 对话请求经 New API 成功；模型列表符合预期 | **已迁移-测试绿**（含 `missing_credentials_hint` 桌面配置报错正则回归用例；真实对话待 Phase 6 双跑） |
| A7 | New API 登录会话：token 校验、刷新、注销吊销、账号切换、portal/推理 URL 同步、会话冲突文案 | 5a15d2f442 7ed2295f49 61862c2329 a675b162df dd5ab57842 d6993110b3 | `plugins/model-providers/newapi/` + `plugins/forx-newapi-auth/`（`/api/plugins/newapi-provider/auth/*` 一级路由挂载）+ `desktop/plugin.js` | 登录→对话→注销→再登录；双 HOME A→B→A 隔离 | **已迁移-测试绿**（Python + 双 HOME + 路由挂载测试 + vitest 绿） |
| A8 | 企业知识库：默认官方账号自动登录、会话 ID 配对、数据集隔离、账号显示 | 7963cb737e、f9d81da71c(部分) | `plugins/enterprise-kb/`（含 `desktop/plugin.js` + `forx-brand/bootstrap.py` 离线启用） | 两个账号的数据集互不可见 | **已迁移-测试绿**（Python + vitest 绿；构建期随包注入就绪） |
| A9 | `FORX_HOME` | f9d81da71c(部分) | `scripts/forx/forx`、`forx.cmd`（设 `HERMES_HOME`）；`rebrand.mjs` 写入 `HERMES_BUNDLE_ENV_JSON` (`HERMES_DATA_DIR_SUFFIX="-forx"`) | `forx` 与 `HERMES_HOME=... hermes` 行为一致；桌面直启亦隔离数据目录 | **已迁移-测试绿**（启动器+覆盖层测试绿，POSIX case 在 Windows 跳过；打包直启待 runner 验证） |
| A10 | Cupertino 皮肤与默认主题 | b71cb911a1 b393f64df6 | `plugins/forx-brand/skins/cupertino.yaml` + `plugins/forx-brand/bootstrap.py` + `plugins/forx-desktop/desktop/plugin.js`（`THEMES_AREA` 注册 `cupertino` 桌面主题） | `display.skin=cupertino` 三端重绘 | **已迁移-测试绿**（skin engine + vitest 绿） |
| A11 | 品牌与产品身份：CLI/TUI 文案、logo、图标、窗口标题/AppUserModelId、README、zkjg.com URL、版本号 | 74f62fec2d 873366ec0b e9bb569659 368d921354 02f0e1e086 f950c077b9 df867094b3 4d0180444e a4cb5a6bc8 5394aef19f 7649e8e41e + 全部 `release:`/`bump desktop version` 提交 | 皮肤 `branding` 段 + `scripts/forx/rebrand.mjs` 覆盖层（appId `com.zkjg.forx.*`、exe 身份、图标、NSIS/ZIP、`dmg.*`、7 个 `desktop/plugin.js` 注入、tag 版本同步） | 打包产物名称/图标/appId 正确；`git status` 干净 | **已迁移-测试绿**（覆盖层单测 + `rebrand.mjs check` + desktop typecheck/build 绿；打包产物待 runner 验证） |
| A12 | 发布流水线：Windows/macOS 桌面发布、安装脚本适配 | 9ee41e4b0d a625231782 cba3eac213 b38c5621fa 53f7e53b0f a5c625b984 7b618399a1 bc2240bf79 | `.github/workflows/forx-release-desktop.yml` + 覆盖层（Windows NSIS/ZIP + macOS DMG/ZIP → GitHub Releases）+ `docs/forx/RELEASE_NOTES.md` | 一次完整发布成功 | **已迁移-待 runner 验证**（纯 GitHub Releases 流水线已落地，待 GitHub Actions runner 实测） |
| A13 | ForX 官网与技能中心站点 | 2cc2bc87e8 66dd05bb83 78384ce676 e964dc4afe | 独立仓库（Fumadocs 或任意栈） | 站点上线；fork 内 `website/` 与上游一致 | **独立迁出（fork 内 `website/` 保持零差异）** |
| A14 | 桌面 zh 语言包、工具活动本地化 | d8e77a9da9(部分) 及 i18n 系列改动 | `plugins/forx-desktop/desktop/plugin.js`（`ctx.i18n.registerAppLocale` 全局补全 + `ctx.i18n.register` 面板文案）+ 上游原生 `zh.ts` | 桌面切换 zh 后界面与 ForX 面板文案正确 | **已迁移-测试绿**（`forx-desktop` vitest 绿） |
| A15 | forx-ppt 预览读取（MEDIA 文件） | 76f18c396b | `plugins/forx-desktop/desktop/plugin.js`（`TOOL_MEDIA_RENDERER_AREA` 自定义 PPT `MEDIA:` 预览卡片） | 生成的 PPT 图片在聊天中可预览 | **已迁移-测试绿**（`forx-desktop` + `forx-ppt` vitest 绿） |

### 6.2 B 类：由上游替代、走上游 PR、或直接删除（7 组）

| 编号 | 功能 | 涉及提交 | 处理 | 验收 | 状态 |
|---|---|---|---|---|---|
| B1 | cherry-pick 的上游修复（14 个，保留原作者） | a6e53dbfb6 7202e7801c 434b18ee6e d783e7dcdb 8dea8b92e3 eb859aac40 ac585424d3 1fce5e3617 9d66209d5e 0250554418 ac3f5b354d 6f84f97548 4349a86775 eeddfc081d | **删除**。新基线 `44177ae08f` 已全部包含 | 无需操作；rebase 自动丢弃 | **已完成-直接丢弃** |
| B2 | 改写式回港（作者被重置为 CamilleZxt） | 02a56ad040 ece51c6ee4 04a9696423 bb55e07841 9ebc4b7722 4d8cafa8d3 | **删除**；逐项确认上游已全部覆盖 | FTS 节流 (`persistence/sqlite/admin/_maintenance.py`)、附件重放 (`agent/image_replay.py`)、溢出尾部预览 (`tools/results.py`)、缓存时钟 (`agent/prompt_cache_clock.py`)、pypdf 兼容 (`pdf_fill_form.py`)、技能缓存失效 (`agent/skill_commands.py`) | **已逐项核实-直接丢弃** |
| B3 | cron 收件箱 / 停止运行 / 错过策略 / 缓存键 | 053077dfeb 50ccf0ec2a b08b2e5503 | **删除**，使用上游 `cron/inbox.py`、`gateway/session_inbox.py`、`apps/desktop/src/app/cron/` (`catch-up-field` / `RunStopAction`) | 桌面 cron 页可见收件箱与停止操作 | **已核实上游覆盖-直接丢弃** |
| B4 | 插件批量升级 / 桌面卸载 / 目录回退 / 统一浏览器 | e52aa04d5c 29dbe4fb11 77d3bd63ce e542f965d9 | **删除**；上游 `hermes_cli/plugins_cmd.py` 与 `apps/desktop/src/app/capabilities/plugins/` (`plugin-uninstall.ts`、`plugin-update-all.tsx`) 已覆盖 | 桌面端可批量升级/卸载 | **已核实上游覆盖-直接丢弃** |
| B5 | 对上游代码的原创 bug 修复 | aaee99f6c7 94d6094e7f 3880462703 9b0cd8cb23 d8e77a9da9(部分) bd8e83f312(部分) 1e98d40f9a | 1) `aaee99f6c7` (`.as_posix()`)、`94d6094e7f` (`do_install` 类型) 上游已修 → 删除；2) `9b0cd8cb23` 上游已重构为 `<ListRow>`、`d8e77a9da9` 上游已有 `skillActivity` 且 `forx-desktop` 补充 → 删除/已迁；3) `bd8e83f312` 由 `newapi` `missing_credentials_hint()` 内含 `"No API key configured"` 在插件内零差异修复；4) `3880462703`、`1e98d40f9a` 属可选 UI 增强，核心保持零差异，后续按需向上游提 PR | 每项均有明确结论与核心零差异验证 | **已逐项核实-完成处置** |
| B6 | 技能 deep link 一键安装；`forx skills install` 命令名 | 949ac5960f 32aa65cd4d | 前者**删除**（上游原生 `skill-deeplink-install.ts`）；后者由 `scripts/forx/forx` 启动器覆盖 | deep link 与 `forx skills install` 可用 | **已核实-直接丢弃/启动器覆盖** |
| B7 | 微信适配器品牌改动与个人微信向导 | 含于 4d0180444e、54197d80cc | 核心 `apps/desktop` 不再硬改品牌文案（保留上游 `platform-copy.ts`）；个人微信扫码/依赖向导已由 `forx-desktop` 插件页承担（C3） | 微信渠道与 ForX 向导面板可用 | **已迁移至插件-核心零差异** |

### 6.3 C 类：需要维护者取舍（6 组）

每项给出选项、建议与当前状态；终态必须在切换前确定（§2.3 S3）。

| 编号 | 功能 | 涉及提交 | 缺口/现状 | 选项 | 建议 | 状态 |
|---|---|---|---|---|---|---|
| C1 | Composer 内嵌知识库选择器 | ee946bbab3 及 `kb-picker-popover.tsx` 系列 | `COMPOSER_AREAS.leading` ✅（`+` 旁原生控件槽，Phase 4 `c11ee4fb06` 已直接还原原位） | ① 使用 `COMPOSER_AREAS.leading`（零差异，原位还原）② 改放 `composer.top` 横幅 | **①（已在代码落地）** | **已落地-vitest 绿** |
| C2 | 自动更新：GitHub Releases 检查与安装器接管、Gitea 镜像回退、自定义更新 API | 6616a030f1 3ad6fc47d6 7b7f744b70 | feed 基址构建期注入 ✅（`CLOUDFLARE_R2_PUBLIC_URL`）；Windows 走 NSIS/ZIP 且无 R2/OSS 存储 | ① 配 R2/OSS 后启用原生更新器 ② GitHub Releases 分发 + 插件内"检查更新与跳转下载（含加速入口）"面板 ③ 登记补丁保留 Gitea 回退 | **②（已定稿）**；放弃 Pages/Gitea；未来上 R2/OSS 时平滑升级为 ① | **已落地-vitest 绿**（`forx-desktop` 已实现，待 release runner 实测） |
| C3 | 首次启动自动弹出向导（微信扫码、依赖安装） | 54197d80cc | 向导页/面板 ✅（`ROUTES_AREA` + `SIDEBAR_NAV_AREA` `/forx-guide`） | ① 插件页 + 侧栏入口 + 本地默认启用（零差异）② 登记补丁接管 onboarding 流程 ③ 放弃向导，改为文档 | **①（已落地）** | **已落地-vitest 绿** |
| C4 | 替换 pin 前校验引擎与 ForX SDK 要求 | 88fd0b6859 | 无安装钩子 ❌ | ① forx-publisher 发布时校验 (`_check_plugin` `requires_forx`) + 插件自检 ② 上游提 pre-install hook PR ③ 登记补丁 | **①（已落地）** | **已落地-测试绿**（`test_forx_publisher_plugin.py` 15 passed） |
| C5 | Web 仪表盘品牌与收件箱页 | 4d0180444e(部分) 053077dfeb(部分) | `web/` 无插件系统 ❌ | ① 标题/图标走覆盖层（`rebrand.mjs` 写入 `apps/desktop/index.html`、`web/index.html` 等品牌位），页面接受上游样式 ② 登记补丁 | **①（已落地）** | **已落地** |
| C6 | 技能中心 / 插件目录源指向 ForX GitHub Pages | 6b0175bee3 | 目录 URL 硬编码 ❌ | ① ForX 条目留 in-tree YAML (`plugin-catalog/forx-*.yaml`)，上游 live 目录照常 ② 上游提"可配置目录镜像"PR ③ 登记补丁 | **①（已定稿）**，核心保持零差异，按需再向官方提 PR | **已定稿（采用①，零差异）** |

---

## 7. 仓库与分支模型

### 7.1 修复 remote 配置

当前 `.git/config` 含一段以 URL 命名的损坏 remote（`[remote "https://github.com/NousResearch/hermes-agent.git"]`，带 `promisor`/`partialclonefilter`），`.git/shallow` 残留 `official/v1.0.0` 嫁接。执行：

```bash
git config --remove-section "remote.https://github.com/NousResearch/hermes-agent.git" || true
git remote remove official 2>/dev/null || true
git update-ref -d refs/remotes/official/v1.0.0 2>/dev/null || true
git remote add upstream https://github.com/NousResearch/hermes-agent.git
git fetch upstream --unshallow
git fetch upstream main
git config rerere.enabled true
```

### 7.2 分支

| 分支 | 基线 | 用途 | 保护 |
|---|---|---|---|
| `upstream/main` | — | 只读镜像 | — |
| `main` | `upstream/main` + 白名单差异 | **发版分支**；切换后只接受 ff | 保护分支，禁止直接 push |
| `forx-v2` | `upstream/main` | 迁移工作分支（Phase 1–5） | — |
| `forx/<topic>` | `forx-v2` | 单个功能组迁移 | PR 合入 `forx-v2` |
| `legacy/main-v0.1.21` | 现 `main` `d6993110b3` | 旧发版线冻结 | 切换后只接受热修 |
| `sync/<date>` | `upstream/main` | 每周同步验证 | 自动开 PR |

### 7.3 标准同步流程（SOP）

```bash
# 1. 拉取
git fetch upstream
# 2. 冲突雷达（不触碰工作区）
git merge-tree --write-tree --name-only main upstream/main     # 退出码 1 = 有冲突
# 3. 快进
git checkout main && git merge --ff-only upstream/main
# 4. 验证（见 §9）
scripts/run_tests.sh tests/plugins/ tests/hermes_cli/test_plugin_catalog.py
cd apps/desktop && pnpm vitest run && cd ../..
# 5. 核心差异 KPI（§12.A），必须 ≤ 10
# 6. 推送
git push origin main
```

有 `forx/*` 补丁分支时先 `git rebase upstream/main`，已上游化的 `cherry-pick -x` 提交会被自动丢弃。

### 7.4 回港纪律

- 只允许 `git cherry-pick -x <sha>`，禁止 `-e` 改消息以外的任何编辑；冲突时放弃回港，改为等上游发版或登记补丁。
- 回港提交必须在矩阵 B5 中登记，下次同步时复核是否已上游化。
- 禁止用 AI 代理"按上游提交重新实现"——这是 add/add 冲突的唯一来源。

### 7.5 CI 策略

- **上游 workflow**：文件保持与上游一致，在 GitHub Actions 页面对每个 workflow 执行 *Disable workflow*（零文件差异）。已在 `docs/forx/upstream-workflows-disabled.md` 列出清单，须在切换前逐个禁用打勾。
- **ForX workflow**：只使用 `forx-` 前缀：`forx-release-desktop.yml`、`forx-catalog-sync.yml`、`forx-upstream-radar.yml`、`forx-sync-verify.yml`。
- **同步验证门禁（`forx-sync-verify.yml`）**：每次追新 PR 或插件改动时必须通过：
  1. `plugin_validate_private_imports.py` 私有导入守卫（确保插件未跨过 `plugin_api.json` 边界）；
  2. `node scripts/forx/rebrand.mjs apply` → `apps/desktop` `typecheck` / `build` / `vitest` → 恢复工作区并跑 `rebrand.mjs check`（确保覆盖层与最新上游代码及 `@hermes/plugin-sdk` 保持兼容）；
  3. ForX 插件 Python 测试（`tests/plugins/`、`tests/forx/`）与桌面端 vitest（`plugins/*/tests-ui`）。
- **冲突雷达**（每日，示例）：

```yaml
name: forx-upstream-radar
on:
  schedule: [{ cron: "0 2 * * *" }]
  workflow_dispatch: {}
permissions: { contents: read, issues: write }
jobs:
  radar:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { fetch-depth: 0 }
      - name: Detect conflicts against upstream/main
        run: |
          git remote add upstream https://github.com/NousResearch/hermes-agent.git
          git fetch --no-tags upstream main
          set +e
          git merge-tree --write-tree --name-only origin/main upstream/main > radar.txt
          rc=$?
          set -e
          if [ $rc -ne 0 ]; then
            gh issue create --title "Upstream sync: conflicts detected" \
              --body "Conflicted paths (merge-tree dry run):" --body-file radar.txt \
              --label upstream-sync || true
          fi
        env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
```

---

## 8. 实施阶段

每阶段独立可验证、可回滚。工期为净投入估算。

### 8.0 Phase 0 执行记录（2026-12-22）

| 项 | 结果 |
|---|---|
| 备份 | `D:\hermes-forx-backup\forx-main-2026-12-22.bundle`（779 MB，`git bundle verify` 通过） |
| remote | 删除以 URL 命名的损坏 remote 段；新增 `upstream`，fetch refspec 仅 `main`；`rerere.enabled=true` |
| 遗留清理 | 删除 `refs/remotes/official/v1.0.0`（当初 `--filter=blob:none` 拉取，只有提交/树无 blob，导致 fetch 协商生成"91313 unresolved deltas"）；移除 `.git/shallow`（备份为 `D:\hermes-forx-backup\shallow.bak`）后 fetch 成功 |
| upstream/main | `44177ae08f`（2026-12-21）；`main..upstream/main` = 54,233；merge-base 不变 `0f02b4d434` |
| 分支 | `legacy/main-v0.1.21` → `d6993110b3`；`forx-v2` → `upstream/main` |
| worktree | `D:\hermes-forx-v2`（`forx-v2`），`D:\hermes-forx` 保持 `main`，互不影响 |
| §12.C 核实 | 六项全部完成，结果见 §5 / §6.3 / §12.C |
| 待人工 | GitHub Actions 页面禁用上游 workflow（本机无 `gh`，需在网页操作并记录到 `docs/forx/upstream-workflows-disabled.md`） |

### 8.1 Phase 1 执行记录（2026-12-22）

提交 `6a7605d0a6`（118 文件，+23,950）：四插件目录、5 个 `plugin-catalog/*.yaml`、6 个测试文件；`docs/requirements/forx-ppt-plugin-prd.md` 移入 `docs/forx/`。

**为适配上游所做的改动（全部在插件/测试内部，核心零改动）**

| 文件 | 改动 | 原因 |
|---|---|---|
| `plugins/forx-context/analyzer.py` | 改用 `persistence_assembly.open_persistence_reader` + `sessions.resolve_id/get`、`messages.read_transcript(TranscriptView.ALL)`、`list_sessions(SessionQuery, SessionWindow)` | 上游移除旧会话存储；`hermes_state.SessionDB` 已废弃（v0.27.0 移除）且不再承载 `update_token_counts` 等方法 |
| `tests/plugins/test_forx_context_plugin.py` | 以 `NewSession/NewMessage/UsageDelta` 造数据 | 同上 |
| `plugins/forx-ppt/storage.py` | `from sqlite_support import open_db` | `open_db` 定义模块迁移 |
| `plugins/paper-compare/service.py` | `auth_lattice.current_lattice_state()` → `hermes_cli.auth.get_provider_auth_state("latticecode")` | fork 独有模块不存在；语义等价 |
| `plugins/paper-compare/{storage,runtime_setup,service,build_release}.py` | 租约先关句柄再删锁文件；npm-cli 兼容 Windows 布局；sidecar 就绪行改线程读取（`select` 不接受管道）；YAML/JSON 显式 UTF-8 | Windows 正确性（旧 main 在本机同样失败，属既有问题） |
| `tests/plugins/test_paper_compare_plugin.py` | 复制安装代替符号链接 | 本机无符号链接特权（WinError 1314） |
| `tests/plugins/test_paper_compare_storage.py` | 符号链接开发安装迁移测试在 win32 跳过 | 该安装形态在 Windows 不存在 |
| `tests/plugins/test_paper_compare_package.py` | Git 交付测试标记 `@pytest.mark.allow_network` | 上游安装事务会下载工作区 Python 工具链（上游约定标记） |

**测试结果（Windows，每文件独立进程，复用 fork 的 py3.11 venv）**：forx-context 6/6 · forx-ppt 2/2 · forx-publisher 14/14 · paper-compare package 2/2（联网项约 5 分钟）· storage 1 通过 1 跳过 · plugin 1/2（阻塞于 Phase 2）。

**发现与决定**

- 上游 manifest 加载器把 `requires_forx`、`capabilities` 视为未知字段：仅告警、不影响加载。保留为 ForX 元数据；是否改用 `requires_hermes` 在 Phase 4/5 结合 C4 一并决定。
- 上游运行器按文件子进程隔离测试；合并多文件于一个进程会触发 `cli` 模块名冲突（forx-ppt/publisher/context 各有 `cli.py`），本地验证须逐文件运行。
- 上游 `pm` 安装事务默认为插件工作区准备受管 Python（下载 python-build-standalone）；插件安装类测试天然联网。
- paper-compare 的 `runtime/node_modules` 需 `npm ci --omit=dev --ignore-scripts`（纯 JS 依赖，5 个包）。

### 8.2 Phase 2 设计（2026-12-22，已定稿，实施中）

**fork 现状**：认证逻辑集中在 fork 独有的新文件（`auth_lattice.py` 967 行、`auth_ragflow.py` 412 行、`free_tiers.py`、`web_routers/enterprise_kb.py`、`tui_gateway/methods_enterprise_kb.py`），另有约 370 行小钩子打进核心（`auth.py`、`runtime_provider.py`、`providers.py`、`anon_auth.py`、`free_tier_bootstrap.py`、`models_reasoning_caps.py`、`model_switch_providers.py`、`web_models.py`、`methods_free_tier.py`、`web_routers/oauth.py`）。

**上游契约**（`providers/base.py::ProviderProfile`，"provider-owned auth / Lane L2 credential seams"）：`auth_type="plugin-defined"`；`auth_handler(action, args)` 接管 `hermes auth add|status|logout|refresh <name>`；`resolve_api_key_secret()`、`runtime_base_url()`、`refresh_runtime_credentials()`、`remove_credential_source()`、`seed_pool_credentials()`；`supported_reasoning_efforts()`、`fetch_models()`/`discover_models()`、`fallback_models`；`missing_credentials_hint()`；`normalize_model_id()`。TUI/桌面 RPC 用 `register_rpc`。

**映射表（核心钩子 → 插件实现）**

| fork 的核心改动 | `plugins/model-providers/newapi/` 中的替代 |
|---|---|
| `auth.py::_REGISTRY_ROWS` 的 `latticecode` 行、`providers.py` 的 overlay/别名/标签 | `NewApiProfile(ProviderProfile)`：`name="latticecode"`（保留 id，兼容现有用户 `auth.json`/config）、`aliases`、`display_name="New API"`、`base_url`、`auth_type="plugin-defined"` |
| `runtime_provider.py::_OAUTH_RUNTIME_PROVIDERS["latticecode"]` | `resolve_api_key_secret()` + `runtime_base_url()`（登录态里的 `inference_base_url`） |
| `_BESPOKE_STATUS_FUNCTIONS`、`lattice_auth_handler`、`logout_lattice`、`revoke_*` | `auth_handler("status"|"add"|"logout"|"refresh", args)`；注销时吊销 New API 会话并清 `active_provider` |
| `refresh_lattice_token` | `refresh_runtime_credentials(reason)`（401/过期时重铸） |
| `models_reasoning_caps.py`、`web_models.py`、`model_switch_providers.py` | `supported_reasoning_efforts()`、`fetch_models()`（`sync_lattice_models_from_server`）、`fallback_models` |
| `anon_auth.pin_model_for_route`/`route_can_serve_model`（免费层模型策略） | 免费层自动开通已被 fork 关闭（7ed2295f49）；若无匿名身份则策略为空操作。保留 `normalize_model_id` 作为钩子，待确认调用时机 |
| `methods_free_tier.py` 的 lattice 分支 | `register_rpc("free_tier.status")`（桌面 onboarding 读取） |
| `auth.py::resolve_provider` 的中文提示 | `missing_credentials_hint()` |
| `web_routers/oauth.py` 的 `/api/auth/lattice/*` | 插件 `dashboard/plugin_api.py`（`/api/plugins/newapi-provider/auth/*`）；Phase 4 的桌面登录对话框改调此路由 |

`auth_lattice.py` 整体迁入插件的 `newapi_auth.py`，状态继续写 `auth.json`（`hermes_cli.auth` 的 store 助手：读取用 `get_provider_auth_state`，写入用 `_provider_state_transaction`），现有登录态无需迁移。

**企业知识库**：独立插件 `plugins/enterprise-kb/`（保留 id）：`auth_ragflow.py` 原样迁入，`web_routers/enterprise_kb.py` → `dashboard/plugin_api.py`，`methods_enterprise_kb.py` → `register_rpc`。

**FORX_HOME**：`scripts/forx/forx`（bash）与 `forx.cmd`：设置 `HERMES_HOME` 后执行 `hermes`。

**测试**：迁移 fork 的 `tests/hermes_cli/test_lattice_free_tier.py` 等为 `tests/plugins/test_newapi_provider_plugin.py`、`tests/plugins/test_enterprise_kb_plugin.py`；双 `HERMES_HOME` A→B→A（两账号交替登录、注销吊销、数据集隔离）。

### 8.3 Phase 2 执行记录（2026-12-22）

提交 `386145967e`（18 文件，+3,206）。`model-providers/newapi`、`enterprise-kb`、`scripts/forx/forx(.cmd)`、`tests/forx/`。

**关键决策**

| 决策 | 原因 |
|---|---|
| provider id 保留 `latticecode` | 现有用户的 `auth.json`（`providers.latticecode`）与 `config.yaml`（`model.provider`）无需迁移 |
| `auth_type="api_key"` + `env_vars=("LATTICE_API_KEY",)`，而非 `oauth_device_code` | 上游只把**带 env var 的 api_key 插件 profile**镜像进 `PROVIDER_REGISTRY`；OAuth 形态的插件 provider 在辅助客户端路径要求 `create_client` 自带传输（为非 HTTP 协议设计），对 OpenAI 兼容端点不适用 |
| `resolve_api_key_secret()` 只读存储态，不联网 | 状态列表/选择器会频繁调用；token 失效走 `is_stale_credential_error` + `refresh_runtime_credentials` 的**反应式**刷新 |
| 不再自动铸造匿名访客身份 | 与 fork 自身方向一致（7ed2295f49 "disable auto-provisioning"）；已有访客身份仍可解析与续期 |
| 登录/注销/状态路由改到 `/api/plugins/newapi-provider/auth/*` | 插件 `dashboard/plugin_api.py` 由上游在 `/api/plugins/<name>/` 挂载，且已绑定 profile 作用域 |
| 企业知识库为独立插件 `enterprise-kb` | 与推理 provider 无关；工具集 `enterprise_kb`、RPC `plugin.enterprise-kb.*`、路由 `/api/plugins/enterprise-kb/*` |
| `FORX_HOME` 由启动器映射为 `HERMES_HOME` | 零改动 `hermes_constants`；`FORX_HOME` > 显式 `HERMES_HOME` > 平台默认（`~/.forx` / macOS `Application Support/forx`） |

**与 fork 的行为差异（已接受，Phase 6 双跑复核）**

- 5 分钟周期性主动换 token 的逻辑未移植（上游无对应接缝）；服务端轮换的 token 会在首次 401 时被反应式采纳。
- 模型选择器行名固定为 "New API"，不再带 `(用户名)` 后缀。
- `hermes model` 选 latticecode 时走插件自带的 `model_setup_flow`（未登录先登录，再保留/选择账户模型）。

**测试结果（Windows，每文件独立进程）**：newapi provider 33/33 · enterprise-kb 13/13 · 双 HOME 隔离 2/2 · 启动器 1 通过 1 跳过（POSIX）· paper-compare plugin 2/2。另：`test_paper_compare_storage.py` 结果为 1 通过 1 跳过，但运行结束后进程会收到一次伪 `KeyboardInterrupt`（Node 子进程与 Windows 控制台交互，fork 既有现象），本机验证时需单独运行该文件。

### 8.4 Phase 3 执行记录（2026-12-22）

提交 `a9acf0a535`（12 文件，+582）。

| 产出 | 说明 |
|---|---|
| `plugins/forx-brand/` | `skins/cupertino.yaml`（浅色 Cupertino：`#f5f5f7` 底、`#0071e3` 蓝、`#af52de` 紫；`branding.agent_name=ForX`）；`register()` 把皮肤装进 `<home>/skins/`，且仅在 `config.yaml` 本身未指定 `display.skin` 时设为默认（合并后的配置永远带上游默认值 `default`，故必须看原始文件） |
| `scripts/forx/rebrand.mjs` + `branding/forx/rebrand.json` + `branding/forx/icons/` | 构建期覆盖层：`apply` 改写**工作副本**的 `apps/desktop/product-identity.cjs`（variants、appId 前缀、MSIX 组织、cliName）、`scripts/set-exe-identity.mjs`（ProductName/FileDescription/CompanyName/LegalCopyright）、`package.json`（name/productName）并复制图标；幂等；`check` 在已打补丁的树上失败（零差异守卫）。图标从 fork `main` 导出（与上游不同） |
| `.github/workflows/forx-release-desktop.yml` | 由 fork 的 release workflow 移植到上游工具链：pnpm、Node 26、`uv sync --locked --python 3.14 --extra all`、覆盖层、`pnpm run payload`（需 `HERMES_PYTHON`）、`dist:bundled`；feed 基址 `CLOUDFLARE_R2_PUBLIC_URL=https://xtcamille.github.io/hermes-forx/releases` |
| `docs/forx/upstream-workflows-disabled.md` | 需在 Actions 页面禁用的上游 workflow 清单 |

**测试**：rebrand 4/4（pristine 通过、apply 后 identity 为 `ForX / com.zkjg.forx.forx / forx`、幂等、真实 checkout 未打补丁）；forx-brand 4/4（皮肤键完整、安装幂等且 skin engine 可加载、未选皮肤时设默认、尊重用户选择）。

**发现与决定**

- 上游桌面 Windows 目标只有 **MSIX**（`win.target: ['msix']`，builder 格式白名单只含 `dir`/`msix`/`zip`），带外安装需要受信任签名证书（且最低要求 Win11 22H2）；fork 过去发的是未签名 NSIS。**已定稿（v1.6）**：近期在 `rebrand.mjs` 覆盖层将 Windows 目标改为 **`nsis`**（若上游 `prepared-packaging` 隔离器阻断 NSIS 工具链，则以原生支持的 **`zip`** 便携包保底），暂不上未签名 MSIX；未来购置签名证书后再切回 MSIX。
- 上游桌面身份集中在单一模块 `product-identity.cjs`，覆盖层只改这一个文件（+exe 身份脚本 +package.json +图标）即可；`electron-builder.config.cjs` 全部由它派生。
- 桌面 `DesktopTheme`（SF 字体、Apple 终端色）需经 `THEMES_AREA` 注册，归 Phase 4 桌面插件。
- 官网：fork 的 `website/` 定制不再迁入（上游已换 Fumadocs），A13 改为独立仓库。

### 8.5 Phase 4 执行记录与已识别收口项（2026-12-22，进行中）

已提交 `c11ee4fb06`（8 文件，+605）：

| 产出 | 说明 |
|---|---|
| `plugins/enterprise-kb/desktop/plugin.js` | 用上游原生 `COMPOSER_AREAS.leading` 在 `+` 旁原位还原知识库选择器（账号、会话数据集勾选、刷新、个人账号登录），全部请求经 `ctx.rest` 走 `/api/plugins/enterprise-kb/*`；随附 `tests-ui/picker.test.js` |
| `plugins/model-providers/newapi/desktop/plugin.js` | 状态栏账号条目 + 登录/切换/注销弹窗，经 `ctx.rest` 走 `/api/plugins/newapi-provider/auth/*`；随附 `tests-ui/account.test.js` |

**审查新发现的 Phase 4 收口项（v1.6 已定稿技术路线，未落地前不允许切 `main`）：**

1. **后端路由挂载接缝**：`web_server_dashboard.py` 不扫描 `plugins/model-providers/*`，在 `plugins/forx-newapi-auth/`（一级目录）挂出 `/api/plugins/newapi-provider/auth/*` 路由（同时可向 `NousResearch/hermes-agent` 提 PR 让其扫描 `model-providers/*`）。
2. **随包离线注入与本地初始化激活（已定稿，不依赖首启联网）**：
   - 将 `rebrand.mjs apply` 扩展为在构建期把各插件的 `desktop/plugin.js` 注入 `apps/desktop/src/plugins/forx-*/plugin.js`（由 Vite 自动随包编译加载，无需联网、不受 `plugins.enabled` 门禁限制，git 保持零差异）；
   - `forx` 启动器与桌面首启本地初始化为 `forx-brand`、`enterprise-kb`、`forx-ppt` 等随包 `standalone` 插件写入 `plugins.enabled`（零网络依赖）；
   - 通过 `HERMES_BUNDLE_ENV_JSON`（`bundle-env.mjs`）在打包期为桌面端直启注入 `HERMES_DATA_DIR_SUFFIX` / `HERMES_DESKTOP_USER_DATA_DIR`。
3. **发布流水线与覆盖层定稿改造（NSIS/ZIP + GitHub Releases）**：
   - `rebrand.mjs apply`：为 `electron-builder.config.cjs`、`run-electron-builder.mjs`、`prepare-packaging-tools.mjs` 打构建期覆盖层以支持 `nsis`（以 `zip` 作保底），补全 `dmg.title`/`dmg.background`/`linux.maintainer` 与桌面插件注入；
   - `forx-release-desktop.yml`：移除对 `*.appinstaller`、`FORX_FEED_BASE_URL`（GitHub Pages）及 `HERMES_PAYLOAD_TAG` 的依赖，统一走 GitHub Releases 上传 Windows `.exe`/`.zip` 与 macOS `.dmg`/`.zip`；从 tag 自动同步版本号；移除重复 `pnpm run payload`；补齐 `docs/forx/RELEASE_NOTES.md`（并支持 `inputs.release_notes`）。
   - `forx-desktop` 插件按 **C2 选项②** 实现 GitHub Releases 更新检查与下载跳转入口（支持加速链接）。

### 8.6 Phase 4–5 完成与清理收口记录（2026-12-22）

**Phase 4 提交 `7ee080854d`（28 文件，+1307/-64）：**

- `plugins/forx-newapi-auth/`：在一级目录挂出 `/api/plugins/newapi-provider/auth/*`，解决 `web_server_dashboard.py` 不扫 `model-providers/*` 的路由挂载问题（`test_forx_newapi_auth_mount.py` 绿）。
- `plugins/forx-brand/bootstrap.py` & `plugins/forx-desktop/`：完成离线首次初始化写入 `display.skin=cupertino` 与 `plugins.enabled`（`forx-brand`、`enterprise-kb`、`forx-ppt`、`forx-desktop`），注册 `cupertino` 桌面主题（`THEMES_AREA`）、PPT `MEDIA:` 预览卡片（`TOOL_MEDIA_RENDERER_AREA`）、ForX 向导页（`ROUTES_AREA`/`SIDEBAR_NAV_AREA`）、GitHub Releases 检查更新（C2 选项②）及 `registerAppLocale` 全局 `zh` 补全（A14）。
- `plugins/forx-publisher/publisher.py`：在 `_check_plugin` 中接入 `requires_forx` 兼容规范校验（C4）。
- `branding/forx/rebrand.json` & `scripts/forx/rebrand.mjs`：覆盖层扩展 `electron-builder.config.cjs` / `run-electron-builder.mjs` / `prepare-packaging-tools.mjs` 支持 `nsis`/`zip` 与 `HERMES_BUNDLE_ENV_JSON` 注入，并在构建期注入全部 7 个桌面插件到 `apps/desktop/src/plugins/forx-*/`。
- `.github/workflows/forx-release-desktop.yml`、`forx-sync-verify.yml`、`forx-upstream-radar.yml` 与 `docs/forx/RELEASE_NOTES.md`：重构桌面打包流水线为纯 GitHub Releases 分发，加入仓库合规 KPI 与私有导入守卫。

**Phase 5 清理收口与 B1–B7 / 私有导入加固（本轮提交）：**

- **B5 `bd8e83f312` 零差异修复**：`plugins/model-providers/newapi/__init__.py` `missing_credentials_hint()` 加入 `"No API key configured."` 以匹配 `apps/desktop/src/lib/provider-setup-errors.ts` 正则；B1–B7 全部核实并归档于 §6.2。
- **插件私有导入与已删模块修复**：
  - `plugins/forx-context/analyzer.py`：移除对上游已删除模块 `hermes_cli.auth_lattice` 的残留引用，改为读取公开接口 `hermes_cli.auth.get_provider_auth_state("latticecode")` + `hermes_cli.config.load_config_readonly` + `agent.secret_scope.get_secret_str`。
  - `plugins/forx-ppt/dashboard/plugin_api.py`、`plugins/forx-context/dashboard/plugin_api.py`、`analyzer.py`、`plugins/forx-publisher/dashboard/plugin_api.py`：用基于 `hermes_constants`（公开白名单）的 `_local_profile_scope` 替代私有 `_config_profile_scope` 导入。
  - `plugins/forx-ppt/storage.py`：将 `sqlite_support.open_db` 替换为公开的 `sqlite_support.apply_wal_with_fallback`。
  - `plugins/enterprise-kb/auth_ragflow.py` & `plugins/forx-publisher/publisher.py`：分别去除 `auth_constants.httpx` 间接重导出与 `hermes_cli._subprocess_compat.windows_hide_flags`。
- **仓库零差异现状**：白名单外核心差异 **0**。

### 8.7 CI 真实打包验证与首轮追新演练（2026-12-23 ~ 2026-12-28）

**GitHub Actions 实测收口与出包（`forx-v2.0.0-alpha.5`，提交历史见 `6b0499a804`–`8fa092743c`）：**

- **锁定工具链切换**：`forx-sync-verify.yml` 与 `forx-release-desktop.yml` 改用仓库内置 `./.github/actions/setup-pm` 安装锁定版本的 Node / pnpm / uv / Python。
- **插件 Vitest 跨目录解析**：5 个插件 `vitest.config.mjs` 移除 `'vitest/config'` 导入，并将 `vitest`/`react`/`react-dom`/`@testing-library/react`/`nanostores` 等统一 alias 到 `apps/desktop/node_modules/`，配合 `pnpm --dir apps/desktop exec vitest run --root "$ROOT_DIR"` 在干净 runner 全部跑绿。
- **消除运行期 PyYAML 隐藏故障**：排查出 `upstream/main` 已全面转向 `ruamel.yaml`，把 ForX 插件（`forx-brand`、`forx-publisher`、`paper-compare`）及测试中全部 `import yaml` 迁移为公开接口 `hermes_yaml`（`safe_load` / `safe_dump`）。
- **NSIS 与覆盖层打包定型**：`scripts/forx/rebrand.mjs` 新增 `withMarker()` 保留目标脚本首行 `#!/usr/bin/env node`、将 `electron-builder.config.cjs` 改为 `toolsets: { nsis: '0.0.0' }`（规避 `makensis.cmd` 批处理引号截断）与 `publish: null`（避免触发 `GH_TOKEN` 校验）并补齐 ForX 元数据；`ForX Sync Verify` 与 `ForX Release Desktop`（`forx-v2.0.0-alpha.5`）均在云端跑通。

**首轮真实追新演练（2026-12-28，基线 `44177ae08f` → `c7440ec175`）：**

- 清理 `forx-v2.0.0-alpha.1`–`alpha.4` 废旧试跑 tag，保留 `forx-v2.0.0-alpha.5`。
- `git fetch upstream main` 拉取上游 1 周新增的 **3,017 个提交**；执行 `git rebase upstream/main` 重放全部 19 个 ForX 提交：**耗时 8.79 秒、0 冲突、0 人工介入**。
- 变基后实测复核全绿：12 个 Python 单测文件 **86 passed, 1 skipped**（POSIX 用例在 Windows 跳过）、5 套桌面插件 Vitest **26 passed**、`rebrand.mjs apply -> tsc --checkJs -> rebrand.mjs check` 通过、`private_import_findings` 无回归、白名单外核心差异 KPI = **`0`**。

**尚待收尾动作**：
1. 人工下载 `forx-v2.0.0-alpha.5` 按 §9.4 清单双跑验收；
2. 切换默认分支 `main <- forx-v2` 时，按 [upstream-workflows-disabled.md](upstream-workflows-disabled.md) 在 Actions 页面禁用随之进入默认分支的上游工作流（保留 `forx-*` 前缀工作流），再打 `forx-v2.0.0` 正式发版。

### Phase 0 · 准备与核实（已完成，0.5 天）

- 备份：`git bundle create forx-main-$(date +%F).bundle main` 并推送异机。
- 执行 §7.1；确认 `git merge-base main upstream/main` = `0f02b4d434`。
- 创建 `legacy/main-v0.1.21` 指向 `d6993110b3`；从 `upstream/main` 创建 `forx-v2`。
- 在 Actions 页面禁用上游 workflow，记录清单到 `docs/forx/upstream-workflows-disabled.md`。
- **完成 §12.C 待核实项**（6 条），更新 §5 与 §6.3 定稿。
- 产出：本文档 v1.1（含核实结果）；回滚：删除新分支即可。

### Phase 1 · 四插件迁移（1–2 天）

- 将 `plugins/forx-ppt`、`forx-publisher`、`forx-context`、`paper-compare` 原样复制到 `forx-v2`；复制 `plugin-catalog/forx-*.yaml`。
- 修复对上游内部路径的 import（只允许 `@hermes/plugin-sdk`、`hermes_cli.*` 公开门面、`tools.registry` 等 §5 列出的稳定入口）。
- 为 A15 用 `TOOL_MEDIA_RENDERER_AREA` 重做预览读取。
- 运行四插件测试；桌面 `pnpm vitest run`；手工打开四个面板。
- 验收：A1–A5、A15 全部"已迁移-测试绿"。回滚：丢弃分支。

### Phase 2 · 认证与 Provider（3–4 天）

- 新建 `plugins/model-providers/newapi/`：端点、免费层、模型目录与优先级、多模型选择、登录/校验/刷新/注销吊销（A6、A7）；必要时配合一级目录路由壳使 `dashboard/plugin_api.py` 挂载。
- 新建 `plugins/enterprise-kb/`：企业知识库会话与数据集隔离（A8）。
- `scripts/forx/forx` 启动器：设置 `HERMES_HOME` 后调用上游入口（A9）。
- 测试：插件单测；双 `HERMES_HOME` A→B→A（两个账号交替登录，数据集与会话互不泄漏）；注销后 token 失效。
- 验收：A6–A9 全绿。回滚：删除对应插件目录（旧 main 不受影响）。

### Phase 3 · 皮肤、品牌与覆盖层（2–3 天）

- 编写 `plugins/forx-brand/skins/cupertino.yaml`（含 `branding` 段）；桌面插件注册 `THEMES_AREA`（A10）。
- 编写 `scripts/forx/rebrand.mjs`：读取 `branding/forx/rebrand.json`，在**构建工作副本**中改写产品名、appId、exe 身份、图标、窗口标题、版本号；`forx-release-desktop.yml` 在打包前调用，产物不含任何提交差异（A11、A12）。
- 官网迁出为独立仓库；`forx-v2` 中 `website/` 与上游一致（A13）。
- README 策略：不改上游 `README*.md`；ForX 说明放 `docs/forx/README.md`，GitHub 仓库"About"指向它。
- 验收：打包产物身份正确；`git diff upstream/main -- apps/ pyproject.toml package.json` 为空。回滚：删除 `branding/`、`scripts/forx/`。

### Phase 4 · 桌面插件化（3–5 天）

- 桌面插件实现（`plugins/enterprise-kb/desktop/`、`plugins/model-providers/newapi/desktop/` 及 `plugins/forx-desktop/`）：
  - `COMPOSER_AREAS.leading` 实现 `+` 旁知识库选择器（C1，已由 `c11ee4fb06` 落地）；
  - `STATUSBAR_AREAS` 实现 New API 账号状态与登录/注销弹窗（A7，已由 `c11ee4fb06` 落地）；
  - `ctx.i18n.registerAppLocale` 注册整端 zh 语言包扩展，结合 `ctx.i18n.register` 注册插件本地化文案（A14）；
  - `THEMES_AREA` 注册桌面 `DesktopTheme`（A10）；`TOOL_MEDIA_RENDERER_AREA` 注册 PPT 媒体预览（A15）；
  - `ROUTES_AREA` + `SIDEBAR_NAV_AREA` 实现向导页（微信扫码、依赖检测）（C3）；
  - 更新检查面板：按 C2 定稿方案② 调用 GitHub Releases API 展示最新版本、更新说明与跳转/镜像下载入口；
  - 补全 `rebrand.mjs` 对桌面插件的构建期注入、NSIS/ZIP 目标、`HERMES_BUNDLE_ENV_JSON` 配置、`newapi` 一级路由挂载与 `forx-release-desktop.yml` 流水线修复。
- forx-publisher 发布时执行引擎/SDK 要求校验（C4）。
- Web 仪表盘：标题/图标由覆盖层注入（C5）。
- 验收：C1–C5 按 §6.3 定稿方式通过；`pnpm vitest run` 与真实打包应用冒烟全绿。回滚：禁用插件或回退覆盖层。

### Phase 5 · 清理与收口（1 天）

- 删除 B1、B2（逐项确认）、B3、B4、B6 对应内容；B5 逐项在 `upstream/main` 复现并提 PR 或删除。
- 执行 §12.A KPI 命令，核心差异 ≤ 10；超出则逐文件归位（进白名单或登记补丁）。
- 启用 `forx-upstream-radar.yml`、`forx-sync-verify.yml`。
- 验收：S1、S2 达成。回滚：不合并。

### Phase 6 · 并行双跑与切换（1–2 周日历时间）

- `forx-v2` 打包为内测版，与旧 main 并行运行；内测用户执行 §9.4 验收清单。
- 每周 `git rebase upstream/main` 验证同步成本（应 ≤ 10 分钟）。
- 全部通过后：`main` 重置为 `forx-v2`，打 tag `forx-v2.0.0`，发公告；`legacy/main-v0.1.21` 冻结。
- 回滚：`git checkout -B main legacy/main-v0.1.21` 并重新发版。

---

## 9. 验证策略

### 9.1 分层

| 层 | 内容 | 命令 |
|---|---|---|
| 单元 | 四插件 + newapi 两插件 | `scripts/run_tests.sh tests/plugins/` |
| 集成 | 目录条目、CLI、双 HOME | `scripts/run_tests.sh tests/hermes_cli/test_plugin_catalog.py tests/plugins/` |
| 桌面 | vitest + e2e | `cd apps/desktop && pnpm vitest run && pnpm run e2e` |
| 同步 | 干跑 + KPI | §7.3 步骤 2、5 |

**禁止裸跑 `pytest`**（上游 `scripts/run_tests.sh` 保证 CI 对等：凭据清空、`TZ=UTC`、临时 `HERMES_HOME`、按文件子进程隔离）。

### 9.2 双 HOME（A→B→A）

```
A=临时目录1（账号甲，数据集 X）  B=临时目录2（账号乙，数据集 Y）
A 登录 → 对话 → 查看知识库；B 登录 → 对话 → 查看知识库；回到 A → 状态与离开时一致
断言：B 看不到 X，A 看不到 Y，A 的会话在往返后不变
```

### 9.3 同步成本度量

每次 rebase 记录：耗时、冲突文件数、需人工介入的补丁数。目标：冲突 0、人工 0、耗时 < 10 分钟。

### 9.4 双跑验收清单（人工）

| 场景 | 通过标准 |
|---|---|
| 登录/注销/切换账号（New API） | 与旧版一致；token 吊销生效 |
| 企业知识库选择与隔离 | 两账号数据集互不可见 |
| 对话（qwen3.8-27b-5090） | 成功；模型列表与优先级正确 |
| forx-ppt 全流程 | 文档→PPT→预览→导出 |
| forx-publisher 发布 | 测试插件进入目录并可安装 |
| 技能 deep link 安装 | 一键安装成功并有提示 |
| 主题切换 | Cupertino 三端一致 |
| 打包身份 | 名称/图标/appId/更新检查正确 |
| cron 收件箱与停止 | 与上游一致可用 |
| Windows/macOS 安装 | 安装、启动、卸载正常 |

---

## 10. 风险与应对

| 风险 | 可能性 | 影响 | 应对 |
|---|---|---|---|
| 上游 SDK/API 变化导致插件需改 | 高 | 中 | 插件测试隔离；每次同步先跑插件测试 |
| C 类扩展面不足 | 中 | 中 | 登记补丁（≤5）+ 上游 PR；§6.3 已给出零差异备选 |
| 认证迁移引入安全回退 | 中 | 高 | 双 HOME E2E；注销吊销专项测试；双跑期重点观察 |
| 迁移期间上游再次结构重写 | 中 | 中 | 每周 rebase `forx-v2`；差异小所以成本低 |
| 上游 workflow 在 fork 误触发 | 低 | 低 | Phase 0 统一禁用并记录 |
| 官网迁出期间链接失效 | 低 | 中 | 先建新站再切 DNS |
| GitHub 网络不稳影响分析/同步 | 中 | 低 | 镜像/重试；本文 §12.C 命令可离线复用 |
| 行为差异被用户感知 | 中 | 中 | 双跑 + 内测灰度；保留 `legacy` 分支一键回滚 |
| 上游 Windows 安装包只有 MSIX（须签名且限 Win11 22H2+），ForX 历史发未签名 NSIS | 高 | 中 | 已定稿：覆盖层切 `nsis`（`prepared-packaging` 若阻断工具下载则以原生 `zip` 保底），暂不上 MSIX；未来购置签名证书后再切回（§8.4、§8.5） |
| 仓库 `plugins/` 下的桌面半边与 `standalone` 插件开箱未激活 / `newapi` `plugin_api.py` 路由未挂载 | 高 | 高 | 已定稿：`rebrand.mjs` 构建期将各 `desktop/plugin.js` 注入 `apps/desktop/src/plugins/`；`newapi` 路由经一级插件目录壳挂载（并提上游 PR）；首启走随包离线激活 + `HERMES_BUNDLE_ENV_JSON`，不依赖联网（§8.5） |
| `forx-release-desktop.yml` 产物与更新配置失配（`.appinstaller` 被删、双重 `releases/`、缺 Pages、tag 版本未同步） | 中 | 高 | 已定稿：转为纯 GitHub Releases 分发（C2 选项②），Phase 4 按 §8.5 清理 workflow 后在真实 GitHub Actions runner 跑通全流程打包验证 |

---

## 11. 切换与回滚

**切换前检查**：S1–S5 全部满足；§6 矩阵无"待定"；登记补丁 ≤ 5 且各有 PR；`docs/forx/` 文档更新。

**切换动作**：`main` ← `forx-v2`（ff 或 reset 并公告）；tag `forx-v2.0.0`；发布说明注明"基线升级至 upstream 2026-12-xx"。

**回滚**：任意时点 `git checkout -B main legacy/main-v0.1.21 && git push --force-with-lease origin main`，重新发版；用户侧重新安装旧版安装包。回滚决策窗口：切换后 2 周内。

---

## 12. 附录

### 12.A 分析复现命令

```bash
# 分叉点与差距
git merge-base forx/main upstream/main
git rev-list --left-right --count forx/main...upstream/main

# 干跑合并（不触碰工作区）
git merge-tree --write-tree --name-only forx/main upstream/main

# 两侧改动文件交集
B=$(git merge-base forx/main upstream/main)
comm -12 <(git diff --name-only $B forx/main | sort) <(git diff --name-only $B upstream/main | sort)

# 核心 KPI：白名单外的差异文件数（目标 ≤ 10，实测当前 forx-v2 为 0）
git diff --name-only upstream/main...forx-v2 \
  | grep -v -E '^(plugins/forx-|plugins/paper-compare/|plugins/model-providers/newapi/|plugins/enterprise-kb/|plugin-catalog/(forx-|paper-compare\.yaml)|branding/forx/|scripts/forx/|docs/forx/|\.github/workflows/forx-|tests/plugins/test_(forx_|paper_compare_|newapi_provider_plugin\.py|enterprise_kb_plugin\.py)|tests/forx/)' \
  | wc -l
```

### 12.B 术语

- **载体**：允许与上游有差异的位置（插件 / 皮肤 / 覆盖层 / 登记补丁）。
- **回港**：把上游提交搬进 fork。合规方式只有 `cherry-pick -x`。
- **覆盖层**：构建期对工作副本的临时改写，不进入提交。
- **双跑**：新旧 main 并行运行同一验收清单。

### 12.C 待核实项 → 核实结果（2026-12-22，基于 `44177ae08f`）

| 项 | 核实内容 | 结论 | 证据 |
|---|---|---|---|
| C2 | 更新器 feed 是否可配置 | **可配置（构建期）**；单一 origin | `apps/desktop/update-feed.cjs`：`feedBaseUrl(CLOUDFLARE_R2_PUBLIC_URL)` 写入 `app-update.yml` |
| C3 | first-run 是否可由插件贡献步骤/自动弹出 | **不可贡献步骤**；可贡献面板 | `first-run/assembly.ts` 使用 `registry`/`adoptContributedPanes`；流程由 `onboarding.start` RPC 与 `$setupGuideOnboarding` 驱动 |
| C1 | composer 更多贡献面 | **`COMPOSER_AREAS.leading` / `actions` 原生支持控件槽**（共 11 个区）；`composerHost` 读写草稿 | `apps/desktop/src/app/chat/composer/contrib.ts`、`sdk/composer.ts` |
| C4 | 插件安装钩子 | **无 pre-install** | `hermes_cli/plugins.py` 60 个 `register_*` |
| B4 | 桌面端卸载 UI | **上游已有** | `apps/desktop/src/app/capabilities/plugins/plugin-uninstall.ts` |
| B3 | 收件箱在桌面/Web 的暴露 | **上游已有**（会话列表未读模型，所有客户端共享） | `gateway/session_inbox.py`、`cron/inbox.py` 文档串、`catch-up-field.tsx` |

### 12.D 变更记录

| 版本 | 日期 | 说明 |
|---|---|---|
| v1.0 | 2026-12-21 | 初稿：现状数据、矩阵（A15/B7/C6）、SOP、阶段计划 |
| v1.1 | 2026-12-22 | Phase 0 完成：remote 修复、分支/worktree 建立、§12.C 六项核实并回填 §5/§6.3；新增 §8.0 执行记录 |
| v1.2 | 2026-12-22 | Phase 1 完成（提交 `6a7605d0a6`）：四插件迁移、存储接口/认证/Windows 适配；矩阵 A1–A5 状态更新；白名单加入插件测试路径；新增 §8.1 执行记录 |
| v1.3 | 2026-12-22 | Phase 2 完成（提交 `386145967e`）：`model-providers/newapi`、`enterprise-kb`、FORX_HOME 启动器；矩阵 A4/A6/A7/A8/A9 更新；白名单加入 `enterprise-kb`、`tests/forx/`；新增 §8.3 执行记录 |
| v1.4 | 2026-12-22 | Phase 3 完成（提交 `a9acf0a535`）：`forx-brand` 皮肤插件、品牌覆盖层、发布 workflow 脚手架、workflow 禁用清单；矩阵 A10–A13 更新；新增 §8.4 执行记录 |
| v1.5 | 2026-12-22 | 结合审查结果更新：统一基线计数（54,233 / 93,784 / `upstream/main`）与配置/路由命名；修正 C1（`COMPOSER_AREAS.leading` 原生可用且 Phase 4 `c11ee4fb06` 已落地）；新增长期追新护栏、运行时发现/挂载/激活接缝及发布流水线收口项（§5、§6、§7.5、§8.5、§10）；修正 §12.A KPI 过滤正则与 §7.5 YAML 语法 |
| v1.6 | 2026-12-22 | 定稿三大关键决策：Windows 走覆盖层 NSIS（ZIP 保底，暂不上 MSIX）；C2 定稿为 GitHub Releases + 插件检查下载面板（选项②）；首启采用随包离线注入 + 本地初始化激活，不依赖首启联网 |
| v1.7 | 2026-12-22 | Phase 4 代码完成（`7ee080854d`）及 Phase 5 清理收口：核实 B1–B7、零差异修复 `newapi` 报错匹配与 `forx-context` `auth_lattice` 残留、收敛插件私有导入、补齐 §6.1–§6.3 与 §8.6 状态，核心零差异 KPI=0 |
| v1.8 | 2026-12-28 | 记录 `ForX Sync Verify` 与 `ForX Release Desktop` (`forx-v2.0.0-alpha.5`) 云端打包跑通与修复（`setup-pm`、`hermes_yaml`、`rebrand` shebang/NSIS `0.0.0`/`publish: null`），清理 `alpha.1`–`alpha.4`，完成首轮真实追新演练（`44177ae08f`→`c7440ec175` +3,017 提交，8.79s / 0 冲突 / KPI=0） |
