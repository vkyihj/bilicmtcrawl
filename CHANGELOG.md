# 变更记录

## 版本策略（自 4.0.0 起）

- 采用语义化版本（SemVer）：**MAJOR** = 输出契约破坏性变更；**MINOR** = 新增功能或 JSON 字段；**PATCH** = 修复、文档、测试
- 工具版本单一真源：`bilicmtcrawl.py` 的 `__version__`；`--version`、JSON `generator.version`、git tag 三处保持一致
- `schema` 独立于工具版本，表示 JSON 输出结构版本，字段增删时递增
- 3.3.x 为历史编号（3.3.16 缺号，不再追溯）；发布点以 git tag 为准，不再写入 commit message

## [Unreleased]

### Fixed
- `--union` 热度池未拉完（`hot_partial`）时：终端警告、`view.md` 记录备注，
  并保留热度池检查点供重跑继续补抓（此前会随任务清理）
- 读取旧版楼中楼日志（无 `partial` 字段）时提示其中的失败楼层不会自动重取

### Added
- 测试：新增 6 条（旧 journal 提示/新记录无提示、并集备注含/不含警告、
  未启用不写备注、热度池 partial 警告），总数 96 → 102

### Changed
- 验收：模式 1 + `--union` 全量（`BV1VL411U7MU`）通过：一级 7664
  （时间 5017 + 热度 5018，重叠 2371）+ 楼中楼 13523，共 21187 条；
  6 个 HTTP 412 限流失败楼层经自动重试补齐，`truncation.subreply_rpids=[]`，检查点已清理

## [4.2.1] - 2026-12-12

### Changed
- 文档：补充模式 3 与 `union` 的 JSON 字段说明、`hot_partial` 语义
- 文档：AGENTS 新增「待办 / 已知缺口」

> 无代码与输出变化。

## [4.2.0] - 2026-12-12

### Added
- JSON 顶层新增 `truncation`：`root`（一级评论是否撞 5020）与
  `subreply_rpids`（楼中楼撞单层 2000 的楼层），模式 1/2/3 一致
- 输出 schema 1 → 2（新增字段，向后兼容）
- 测试：补齐楼中楼失败/重试/聚合/续传/EOF 等用例（66 → 96）

### Changed
- 楼中楼短页即停止，每个楼层少一次空页请求与一次延迟
- 抽取 `retry_failed_subreplies`、`record_truncation_notes` 与模式 1/3 收尾编排

### Fixed
- `--union` 未启用时不再输出 JSON `union` 块；修正 README 文件树与 4.1.0 发布日
- 楼中楼末页不满 20 条不再误判为截断；截断状态在断点续传后保留
- 失败楼层不再标记为已完成，续传时重取并替换旧数据

## [4.1.0] - 2026-12-12

### Added
- `--union`：时间主池撞接口 5020 上限时，自动按热度补池并按 `rpid` 合并去重（模式 1/2）
  · 仅在主池 `truncated` 且主池为时间排序时触发；主池网络失败（`partial`）不补池
  · 输出文件名标签为 `union`；JSON 顶层新增 `union`（pools / overlap / merged / skipped）
  · 补池使用独立检查点 `checkpoint_*_root_1.json`，成功后随主池一并清理
- `merge_root_comments` / `fetch_roots_with_union`，版本 4.1.0
- 测试：合并去重、补池触发/跳过、union 落盘用例，共 64 条

### Changed
- 一级评论截断备注措辞改为「主池」；启用并集时额外记录每池条数与重叠数

## [4.0.0] - 2026-12-11

### Added
- 版本单一真源 `__version__` 与 `--version`（输出 `bilicmtcrawl.py 4.0.0 (schema 1)`）
- JSON 顶层新增 `generator`（name/version）与 `schema`，模式 1/2 与模式 3 一致
- `--sort-by time|hot|reply`，抓取排序与输出排序解耦（详见 3.3.20）

### Changed
- 版本体系重置为 4.0.0：3.3.19 的 `信息.md` → `view.md` 属 MAJOR 级输出契约变更

### Fixed
- 输出顺序未跟随所选排序、楼中楼单层截断未写入 `view.md`、同次运行备注重复标题（详见 3.3.19）

v3.3.20 变更记录：
  - 新增：--sort-by time|hot|reply，抓取排序与输出排序解耦（模式 1/2）
      · 用法：按时间排序抓取（覆盖最好），再按热度/回复数输出
      · 文件名仍使用抓取排序标签，避免混淆数据来源
      · JSON 顶层新增 sort: {crawl, output}；TXT 头部同时标注两种排序
      · 模式 3 传入该参数时提示已忽略
  - 测试：新增 --sort-by 解析与输出覆盖用例，共 58 条
  - 文档：README 补充参数用法、JSON 字段与排序说明

v3.3.19 变更记录：
  - 变更：输出目录中的 `信息.md` 更名为 `view.md`
      · 新增常量 VIEW_MD_NAME，save_view_info_md / append_info_md_note 统一引用
      · 旧 out/ 目录中的 信息.md 不做迁移，可手动重命名；新运行直接生成 view.md
  - 修复：模式 1/2 输出恒按时间倒序，与所选排序不符（TXT 头部却标注「排序: 热度…」）
      · 新增 _output_sort_key：时间→ctime、热度→like、回复数→rcount，同值按 ctime 倒序
      · JSON 与 TXT 顺序一致，排序结果稳定可复现
  - 修复：单层楼中楼超过 2000 条时只在控制台告警，不写入 view.md
      · fetch_replies_for_root 增加 truncated 返回值，fetch_replies_with_retry /
        fetch_all_replies 逐层传递；模式 1 与模式 3 均在 view.md 记录被截断的 rpid
  - 改进：同一次运行的多条备注合并到同一个「本次抓取备注」小节，不再重复标题
  - 测试：新增输出排序（热度/回复数）、楼中楼截断、备注合并用例，共 56 条

v3.3.18 变更记录：
  - 测试：tests/ 随仓库发布，用例扩展至 52 条
      · 新增 Wbi 签名、parse_comment、回复树、文本渲染、增量检查点、
        信息.md、模式 1/2 落盘、Cookie 文件、短链分支（mock 网络）等用例
      · 仍全程离线，不读 bilicookie.txt，不写入 out/
  - 维护：.gitignore 移除 /tests/ 忽略项
  - 文档：README 增加「测试」小节

v3.3.17 变更记录：
  - 修复：_truncate_grapheme 截断 ZWJ 组合 emoji 时可能切进字素簇内部
      · 循环增加「下一个字符为 ZWJ/ZWNJ」判断，沿序列回退到边界
      · 影响仅限超长标题的目录名，评论数据不受影响
  - 维护：.gitignore 精简去重；tests/ 改为仓库级忽略（仅本机使用）

v3.3.15 变更记录：
  - 新增：--out DIR 命令行参数与环境变量 BILI_OUT，可指定输出根目录
      · 优先级：--out > BILI_OUT > 脚本所在目录/out
      · 相对路径按当前工作目录解析，支持 ~ 与 $VAR 展开
      · 空值（含仅空白）自动忽略并提示，回退下一优先级
      · 目录无法创建时给出明确提示后退出，不再抛裸 traceback
      · 不带参数时行为不变，仍是纯交互流程
  - 改进：.gitignore 增加 /tmp/ 与仓库根历史爬取产物模式
  - 文档：README 补充参数用法、优先级与示例

v3.3.14 变更记录：
  - 改进：爬取输出统一归档到脚本所在目录的 out/，不再散落在当前工作目录
      · 新增 OUT_DIR_NAME 常量；ensure_output_dir 改以脚本目录为基准，
        生成 out/<视频标题>/ 并自动创建（含 out/ 本身）
      · 与 README 既有「结果保存在脚本同目录下」的描述对齐
      · .gitignore 增加 out/，避免本地爬取数据被误提交
  - 文档：README 输出章节、示例与参数表同步为 out/ 路径

v3.3.13 变更记录：
  - 修复：进度百分比早期虚高——v3.3.12 假定 page.count 含楼中楼并减去
          Σ已抓楼层的 rcount，但 count 实为一级评论数（含楼中楼的 acount
          数值更大），减去 rcount 只会压低分母；现直接以 count 为分母
  - 修复：-400 哨兵只匹配文案 "max offset"，B站改文案后会被当作请求失败，
          重跑永远卡在同一页；现增加本地兜底——offset 已达 API_MAX_OFFSET
          时一律按「数据到底」处理，文案仅作辅助
  - 改进：-400 未命中哨兵时打印服务端原文与当前 offset，便于排查文案变化
  - 文档：README 错误码说明同步为「不依赖文案」的判定方式

v3.3.12 变更记录：
  - 修复（重要）：一级评论超过 5020 条时陷入死循环——接口在 offset > 5000
          （pn > 251）返回 code=-400 "max offset exceeded"，此前被当作网络失败，
          保存检查点后退出；重跑仍从同一页开始，永远失败
      · request_wbi 新增 max_offset_as_end 参数：一级评论翻页收到该错误时
        视为「数据到底」，返回哨兵响应而非 None
      · fetch_root_comments 新增 truncated 标志：撞上限时正常输出已抓数据
        （不再 partial、不再 exit 1），并在控制台与 信息.md 标注截断
      · MAX_PAGES=500 保留为本地保护上限（接口上限会先触发）
  - 修复：page > MAX_PAGES 分支提示「检查点已保留」但实际从未保存；
          现补一次保存，文案改为「本地页数上限」
  - 修复：进度百分比以 page.count（一级+楼中楼总数）为分母，进度永远偏低；
          现用 count - Σ已抓楼层 rcount 估算一级评论总量
  - 文档：README 更新一级评论上限（5020 条 / 接口 offset 上限）与断点续传行为

v3.3.11 变更记录：
  - 修复：进度条预计时间在窄终端被整段裁掉——tqdm 按终端宽度从行尾截断，
          而 [elapsed<remaining] 原本位于行尾；现改为 ETA 前置，裁剪只切进度条
  - 修复：首个楼层处理期间（可能数十秒）ETA 只显示 "?"——tqdm 在 yield 之后
          才计数，此时 rate=0；现改为自算 ETA，未完成首个楼层时显示「计算中」
  - 修复：进度条的「当前用户 / +条数」因 bar_format 缺 {postfix} 从未显示，
          现并入 desc 行首随进度更新
  - 修复（重要）：一级评论翻页失败或撞 MAX_PAGES 时，残缺数据被当作完整结果
          输出且检查点被删除、无法续爬；现返回 partial 标志，中止并保留检查点
  - 修复（重要）：模式1 楼中楼检查点在失败重试/写文件之前就被删除，
          中途中断即丢失全部楼中楼成果；现改为输出成功后再清理
  - 修复：检查点改为「临时文件 + os.replace」原子写入，避免中断写坏文件
  - 改进：楼中楼检查点改为逐楼层追加 JSONL（O(1)/楼层），
          替代原先每5项把全部楼中楼重写一遍的 O(n²) I/O
  - 修复：楼中楼跨页重复（翻页期间新回复插入）——按 rpid 去重
  - 改进：楼中楼超过 MAX_SUB_PAGES 时给出截断警告（原先静默丢弃）
  - 修复：输出文件名时间戳精确到毫秒，避免同秒内多次输出互相覆盖
  - 修复：非 TTY / NO_COLOR / TERM=dumb 时自动关闭颜色，重定向不再混入转义码
  - 修复：b23.tv 短链识别改为大小写不敏感；文件夹名去掉结尾的点/空格
  - 文档：README 与实现对齐（检查点名 .json.jsonl、置顶标记 [置顶][一级]、
          楼中楼检查点按楼层增量写入、一级评论失败即中止等 7 处）
  - 新增 .gitignore：忽略 Cookie（bilicookie.txt）、__pycache__、检查点、
          日志与编辑器/系统文件
  - 修复：HTTP 412 风控拦截此前被归入「其他API错误」，
          只报「第N页请求失败」看不出是风控；现单独重试
          （10*(n+1)+抖动 秒）并提示，与 code=-412 重签分支区分

v3.3.10 变更记录：
  - 修复：模式1 拉完一级评论后立即删除 root 检查点，致使 v3.3.7
          声明的“检查点推迟到全流程成功后清理”实际失效——阶段B
          中断或失败后重跑仍需重爬全部一级评论
  - 现在的清理时机：仅在全流程结束后（阶段B 之后）清理

v3.3.9 变更记录：
  - 修复（重要）：一级评论的置顶评论此前被完全漏抓
      · 接口把置顶评论放在 data.top_replies / data.top(upper|admin)，
        并不在 data.replies 中，且每页重复返回
      · 现按 rpid 去重后并入一级评论；置顶楼层（模式1）的楼中楼也会被正常拉取
      · 每条评论新增 is_top 字段（true=置顶），TXT 以 [置顶] 前缀标记
      · JSON stats 与 TXT 头部新增「置顶评论」计数
      · 楼中楼接口无置顶字段，模式3 不受影响

v3.3.8 变更记录：
  - 修复：模式3（及模式1失败重试）在爬取结束后的交互等待时间
          被计入“总耗时”，显示值远大于真实爬取时间
  - 改进：新增 timed_input() 统一包装输入，自动累计等待秒数
  - 改进：总耗时 = 实际耗时 − 用户输入等待（只反映真实爬取时间）

v3.3.7 变更记录：
  - 修复：API 返回非零 code 时被误当正常响应（可能漏爬或崩溃），改为返回 None
  - 修复：请求过于频繁(-509) 纳入自动重试
  - 改进：用户去重改用 uid（为空回退 uname）
  - 改进：输出文件名排序改用短标签（time / hot / reply）
  - 改进：模式1 一级评论检查点推迟到全流程成功后清理
  - 改进：模式3 的 replies_flat 不再携带 children 字段
  - 清理：移除 fetch_all_replies 中的无效循环
  - 文案/注释：投稿时间、一级评论计数、Cookie 引号说明、步骤编号统一

v3.3.6 变更记录：
  - 新增评论正文配图（content.pictures）：不再丢弃图片链接
  - JSON 每条评论新增两个字段：
      · pictures  —— 原始图片对象列表（img_src/img_width/img_height/img_size）
      · pic_urls  —— 纯图片链接列表（协议相对地址 // 已补全为 https:）
  - TXT 每条评论正文后追加图片链接（仅 URL），模式1/2/3 全部生效
  - JSON stats 与 TXT 头部新增「含图评论数 / 图片总数」统计

v3.3.5 变更记录：
  - 新增自动读取 Cookie：运行前将 Cookie 粘贴到本目录 bilicookie.txt
    （仅一行裸Cookie，无任何标识），脚本自动读取，无需每次手动输入
  - bilicookie.txt 不存在或为空时，自动回退为原交互式粘贴输入
  - 兼容处理：自动剥离文件内容中的 "Cookie:" 前缀、首尾引号与 BOM
