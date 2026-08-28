# AGENTS.md

将下载好的 Arcaea 谱面文件（`dl.zip`）转换为 ArcCreate 可用的 `.arcpkg` 曲包的流水线仓库。

## 环境与运行方式
- 使用 **pixi** 管理环境。运行依赖仅 `pyyaml`；开发依赖（pytest/ruff/mypy）在 `dev` 环境组。
- 一键流水线：`bash run.sh`（薄壳，等价于 `pixi run python -m arcpkg run`）。可从任意目录运行：默认路径锚定仓库根，也可用 `--root` 或 `$ARCPKG_ROOT` 覆盖。
- 单独执行某一步骤：`pixi run python -m arcpkg <子命令>`，子命令见 `--help`：
  `run`（完整流水线）、`unpack`、`sort`、`merge`、`arcproj`、`split`、`archive`、`check`、`etr2byd`（手动工具，默认不参与 run）。
- 工程化命令：`pixi run test` / `lint` / `fmt` / `typecheck`（均在 dev 环境）。
- 不依赖 pixi/python 之外的任何外部命令（解压压缩均由 Python zipfile 完成）。

## 目录布局
- `arcpkg/`：全部实现代码（平铺单包结构）。
  - `cli.py` 子命令入口与 `run` 编排；`paths.py` 路径锚定；`errors.py` 错误体系（所有失败以非零退出码传播）；
  - `loaders.py` 官方 songlist/packlist 加载（损坏 JSON 响亮报错）；`models.py` 数据模型；
  - `naming.py` 命名/本地化取值；`fsutil.py` 硬链接优先拷贝/原子写/内容哈希清单；
  - `yamlio.py` 统一 YAML 发射（保守引号策略见下）；`ziptool.py` 解压压缩；
  - `sort_dl.py` `merge_songs.py` `arcproj.py` `packing.py` `ymlgen.py` `unpack.py` `archive.py` `checkcmd.py` `etr2byd.py` 各步骤。
- `tests/`：pytest 测试。`_world.py` 程序化生成合成输入 zip（**严禁提交任何真实游戏数据**）。
- `in/`：输入区。`dl.zip`（用户放置）、`songs.zip`（**必需**）、`pack.png`（兜底封面 314x756，git 强制提交）。
- `tmp/`：中间产物（`dl/`、`songs/`、`charts/`、`packs/`）。每次 split 阶段重建 `tmp/packs/`。
- `out/`：最终产物 `qings.<真实名>.arcpkg` 及其幂等清单 sidecar `*.manifest.json`。

## 完整流水线
`run` 按序执行下列阶段（`--start-at` 可从中间阶段续跑）：
1. **unpack**：zipfile 解压 `in/dl.zip` 与 `in/songs.zip` 到 `tmp/`，按百分比打印进度；解压后校验顶层 `dl/`、`songs/` 目录存在。已存在目录时弹出三选项菜单（覆盖解压 / 跳过 / 取消）；`-y`/`-f` 免询问直接覆盖，非交互终端等价选「跳过」。`songs.zip` 缺失直接报错。
2. **sort**：把 `tmp/dl/` 中 `name_audio_X -> X.ogg`、`name_X -> X.aff`、无扩展名 `name -> base.ogg`、其余去最长匹配前缀的文件整理到 `tmp/charts/<song>/`（硬链接优先）。遍历顺序确定化；**每轮清空重建 `tmp/charts/`**，杜绝上一轮残留混入本轮产物。
3. **merge**：`songs/` 中 `dl_` 开头文件夹去前缀并入 `charts/<name>/`，其余整文件夹并入；跳过 `tutorial`/`random`/`pack` 目录与散文件。
4. **arcproj**：为每个含 `.aff` 的文件夹生成 `project.arcproj`。字段与 songlist 匹配规则见「易踩的坑」。
5. **split**：按规范化 set 拆分到 `tmp/packs/qings.<显示名>/`（硬链接扇出），写入封面与 pack.yml/index.yml。`--single-pack[=NAME]` 切换单包模式（全部歌曲一个包，封面用 `in/pack.png`）。
6. **archive**：并行（`--jobs`，默认 CPU 核数；zlib 释放 GIL 故线程池足够）把每个包确定性压缩为 `out/<包名>.arcpkg`（固定时间戳、条目排序、`.part` 原子落盘）。
7. **check**（`--skip-check` 可跳过）：自检 index.yml/pack.yml 可解析、chartPath/audioPath 必填且引用存在、jacketPath/videoPath 声明即须存在、levelIdentifiers 无重复、封面存在；error 级发现使 run 以非零退出。

## out/ 幂等语义
- 每个包对应 sidecar `<包名>.arcpkg.manifest.json`（相对路径 -> [size, sha256]）。重跑时内容一致则跳过重新压缩；sidecar 缺失/损坏视为需重建。
- 按 `<publisher>.` 前缀严格清理陈旧产物：源里已删除歌曲对应的旧 `.arcpkg` 会在下次 archive 时被删除并响亮提示；非此前缀的文件不受影响。

## 输入/输出约定
- 下载文件命名规则（sort 依赖）：`name_audio_0..4`（ogg 音频）、`name_0..4`（.aff 谱面）、无扩展名 `name`（基础音频）。
- 归属判定（split）：规范化 set（去末尾 `_append_<数字>`）命中 packlist → 官方包（显示名取 `name_localized` en 否则首个值）；在 songlist 但不在 packlist（如 single）→ 以 set 自身为名成包；完全不在 songlist **或 set 为 null** → 兜底包 `qings.Extra`（内部文件夹 `Extra`，封面回退 `in/pack.png`）；set 为空串视为在 songlist、以 "unknown" 成包（复刻旧实现的边界行为）。
- 封面查找：`songs/pack/1080_select_<canonical 或 sanitized 名>.png`（大小写不敏感）→ 回退 `in/pack.png`。
- identifier 规则沿用旧版：publisher + 文件夹名去空格去下划线；碰撞不改变行为，由 check 告警。

## 易踩的坑
- **未完成下载（`.pre`）**：dl.zip 可能混入 Arcaea 未完成下载的 `.pre` 占位文件。sort 阶段一律跳过并响亮告警（绝不剥掉后缀伪装成成品）；arcproj 阶段发现谱面在而音频全缺时同样排除该曲并告警——两者都属「不完整内容排除 + 警告」策略，指向「重新导出 dl.zip」，结构性问题（目录缺失、JSON 损坏）才走致命路径。
- **YAML 引号策略**：ArcCreate 的 YAML 解析器对部分裸标量会报 `did not find expected key`，因此 `project.arcproj` 的自由文本字段经 `yamlio.free_text` 保守处理——含白名单外字符（非 ASCII、冒号、井号、撇号等）、首尾空白、起首 `-`、YAML 布尔/null 词、纯数字形的字符串一律强制单引号（内部 `'` 由 PyYAML 双写转义）；数字字段保持裸数值（积分浮点先整数化，bpm 浮点舍入两位小数对齐旧行为）。改 emission 逻辑务必跑 `test_yamlio` 与 `test_arcproj`。
- BPM 来源仅为官方 songlist 的 `bpm_base`：缺失或不可解析直接报错终止；`bpmText` 取原始 bpm 字段并数值化（保持旧裸标量类型），缺失回退 bpm_base。
- 定数来自 `difficulties[].rating`（ratingClass 0..4 对应难度），拼成 `Past 9.6`；缺该难度则 `X ?` 且 `chartConstant: '?'`。difficultyColor 总是具体色值（未知难度 `#888888FF`）。
- 双封面都缺时省略 `jacketPath` 字段并告警（不再写悬空引用）；多个视频时确定性改名排序第一个为 `base.mp4` 并告警其余。
- **硬链接不变式**：中间目录间拷贝均为硬链接（跨文件系统自动回退 copy2）。下游只允许目录项级操作（改名/新增/删除），不得原地改写已链接文件内容，否则会波及所有链接位置。
- `etr2byd`（4.aff -> 3.aff，ETR->BYD）为手动工具：`pixi run python -m arcpkg etr2byd tmp/charts [-n] [-f] [-v]`。
- PyYAML 升级可能改变 YAML 发射细节；相关测试断言了字节级输出，失败时人工审阅 diff 后更新断言。

## 工程化
- 测试全部基于合成数据（`tests/_world.py` 现场造 in/*.zip），端到端覆盖完整 run、幂等跳过、陈旧清理、单包模式、损坏 JSON、缺 songs.zip、缺 bpm_base、归档顶层布局错误等场景；`test_arcproj` 锁定 arcproj 字段顺序与字节输出。
- ruff（E/F/I/B/UP/RUF，忽略 RUF001-003 全角标点误报）+ mypy（disallow_untyped_defs）+ pytest 配置均在 `pyproject.toml`；dev 依赖在 `pixi.toml` 的 dev feature。
- 提交进仓库的只有：`arcpkg/`、`tests/`、`run.sh`、`pyproject.toml`、`pixi.toml`、`pixi.lock`、`in/pack.png`、两份 md 文档；`tmp/`、`out/`、`in/*`（除 pack.png）忽略。

## 真实数据冒烟清单（无 CI，发版前手动执行）
1. 放好 `in/dl.zip`、`in/songs.zip` 后连跑两次 `bash run.sh`：第二次应几乎全部 skipped。
2. 抽查任一 `out/*.arcpkg` 导入 ArcCreate：重点确认非 ASCII title/composer（单引号包裹）与 `bpmText: 75 - 210` 类区间值解析正常。
