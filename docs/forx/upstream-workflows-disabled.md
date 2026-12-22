# 上游 workflow 禁用清单

零差异原则下 fork 内的 `.github/workflows/` 文件与上游保持一致；上游的 workflow 在本仓库
**在 Actions 页面逐个 Disable**（不改文件），只保留 `forx-` 前缀的 workflow。

操作位置：GitHub → Actions → 选中 workflow → `...` → **Disable workflow**。禁用后在此表打勾。

| workflow | 用途 | 禁用 |
|---|---|---|
| archive-inputs.yml | 上游发布归档输入 | ☐ |
| bootstrap-installer-build.yml / bootstrap-installer.yml | 上游安装器 | ☐ |
| canary-e2e.yml / canary-release.yml | 金丝雀发布 | ☐ |
| catalog-*.yml | 上游插件目录 CI | ☐ |
| ci.yaml / ci-review-comment.yml | 上游 CI | ☐ |
| codeql*.yml | 代码扫描（可按需保留） | ☐ |
| deploy-docs-vercel.yml / deploy-site.yml | 上游文档站部署 | ☐ |
| desktop-*.yml | 上游桌面发布/冒烟/性能 | ☐ |
| docker*.yml | 上游镜像 | ☐ |
| docs-*.yml | 文档站检查 | ☐ |
| e2e-desktop-*.yml | 上游桌面 e2e | ☐ |
| install-e2e*.yml | 上游安装 e2e | ☐ |
| js-autofix.yml / js-tests.yml / lint.yml | 上游 JS/ lint（CI 用，可按需保留） | ☐ |
| label-rerun.yml / repo-guards.yml | 上游仓库守卫 | ☐ |
| language-packs-pin.yml | 上游语言包固定 | ☐ |
| live-providers.yml | 付费 canary | ☐ |
| nix.yml / osv-scanner.yml / rust-tests.yml / sandbox-image.yml | 上游基础设施 | ☐ |
| pm-bundle.yml / sign-pm-inputs.yml | 上游 pm 签名 | ☐ |
| plugin-catalog-*.yml | 上游目录审核 | ☐ |
| skills-index*.yml | 上游技能索引 | ☐ |
| stable-release*.yml | 上游稳定发布 | ☐ |
| termux-verify.yml / remote-backends.yml | 上游平台验证 | ☐ |
| tests.yml / tests-os.yml | 上游测试矩阵（建议保留 `tests.yml` 作为同步验证） | ☐ |
| windows-*.yml | 上游 Windows e2e | ☐ |

保留：`forx-release-desktop.yml`、`forx-upstream-radar.yml`（Phase 5 启用）。
