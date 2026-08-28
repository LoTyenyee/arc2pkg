# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

详细的项目文档（环境、目录布局、完整流水线、输入/输出约定、易踩的坑）见 @AGENTS.md —— 它是本仓库的权威文档，修改流水线行为时须同步更新它。

## 常用命令

```bash
# 一键执行完整流水线（薄壳；可从任意目录运行，默认路径锚定仓库根）
bash run.sh

# 单独运行某个步骤
pixi run python -m arcpkg sort          # 其余子命令见 --help：unpack/sort/merge/arcproj/split/archive/check/etr2byd

# 工程化检查（dev 环境）
pixi run test        # pytest（全部基于 tests/_world.py 的合成数据，勿提交真实游戏数据）
pixi run lint        # ruff check
pixi run fmt         # ruff format --check
pixi run typecheck   # mypy
```

- 环境由 **pixi** 管理：运行依赖仅 `pyyaml`，dev 依赖 pytest/ruff/mypy 在 dev feature。一律 `pixi run ...`；首次先 `pixi install`。
- 验证改动：`pixi run test && pixi run lint && pixi run fmt && pixi run typecheck` 全绿；涉及产物格式的改动跑端到端合成测试（`test_cli_e2e`）。有真实输入时再手动跑 `bash run.sh` 检查 `out/*.arcpkg`。

## 约定

- 交流、注释、提交信息均使用中文（现有提交历史即如此）。
- 实现代码在根级单包 `arcpkg/` 内，模块间直接 import；不要引入 `sys.path.insert` 或独立脚本互调的旧模式。
- 所有失败路径必须抛 `arcpkg.errors.ArcpkgError`（或其子类），由 cli 统一转非零退出码；禁止 print 后静默 return。
- YAML 发射一律走 `arcpkg.yamlio`（保守引号策略 + width=4096）；不要手拼 YAML 字符串。中间目录拷贝用 `fsutil.link_or_copy`/`copytree_merged`（硬链接不变式见 AGENTS.md）。
