# AGENTS.md

面向在本仓库工作的 AI agent 与自动化脚本。人类贡献者可当速查用。

## 项目是什么

单文件 Python 脚本 `bilicmtcrawl.py`，交互式抓取 B 站视频评论：

- 模式 1 全量（一级评论 + 楼中楼）、模式 2 仅一级评论、模式 3 指定楼层深度爬取
- 输出 JSON + TXT，按视频标题归档到 `out/<标题>/`；`view.md` 存 view 接口完整信息
- 断点续传、Wbi 签名、置顶评论并入、配图保留
- 测试 `tests/test_core.py`（stdlib `unittest`，**全程离线**）

## 常用命令

```bash
python -m unittest discover -s tests -v      # 回归测试（离线，必须全绿）
python bilicmtcrawl.py --help                # 参数说明
python bilicmtcrawl.py --version             # 版本 + 输出 schema
python bilicmtcrawl.py --out /tmp/bili_data  # 真实抓取（需要 Cookie，勿在测试中执行）
```

## 硬性约束（违反即视为破坏）

1. **测试必须离线**：不得请求 B 站、不得读 `bilicookie.txt`、不得写入仓库 `out/`。
   `tests/test_core.py` 的 `tearDownModule` 会校验 `out/` 未被污染。
2. **`bilicookie.txt` 是登录凭据**：已 gitignore，不得提交、不得打印到日志或汇报。
3. **不擅自 commit / push**：只有用户明确指令时才提交，且只 `git add` 本次改动文件。
4. **输出契约变更必须走版本规则**（见下）：改文件名、删/改 JSON 字段属于 MAJOR。
5. **不为测试引入第三方依赖**：`requests` 是唯一必需依赖，`tqdm` 可选。

## 版本规则

采用语义化版本（SemVer），当前 **4.2.1**，输出 schema **2**。

| 位 | 何时递增 | 例子 |
|---|---|---|
| MAJOR | 输出契约破坏性变更（输出文件名改名、JSON 字段删除/改名） | `信息.md` → `view.md` |
| MINOR | 新增功能或新增 JSON 字段（向后兼容） | `--sort-by`、`sort` 元信息 |
| PATCH | 缺陷修复、文档、测试 | 输出排序修正 |

- **单一真源**：`bilicmtcrawl.py` 顶部的 `__version__`；`SCHEMA_VERSION` 单独表示 JSON 结构版本。
- 以下三处必须一致：`--version` 输出、JSON 的 `generator.version`、git tag `vX.Y.Z`。
- `schema` 只在 JSON 字段增删/改名时递增，与工具版本解耦。
- 版本号**不写进 commit message**，发布点用 annotated tag 标注。

### 发版清单

- [ ] 改 `__version__`（必要时同时改 `SCHEMA_VERSION`）
- [ ] `CHANGELOG.md` 顶部加 `## [X.Y.Z] - YYYY-MM-DD`，按 Added / Changed / Fixed 分组
- [ ] README「版本与兼容性」中的当前版本同步
- [ ] `python -m unittest discover -s tests` 全绿
- [ ] commit 后 `git tag -a vX.Y.Z -m "bilicmtcrawl X.Y.Z"`（**不 push**）

## 代码地图

| 区域 | 关键函数 | 职责 |
|---|---|---|
| 终端 | `Ansi` / `cprint` / `timed_input` | 颜色降级；用户输入等待不计入总耗时 |
| 请求 | `parse_cookie` / `encWbi` / `request_wbi` | Wbi 签名、重试、`-412`/`-509`/`-101`/`-400` 处理 |
| 解析 | `extract_pictures` / `parse_comment` | API 对象 → 统一 14 字段评论 |
| 输入识别 | `extract_bvid` / `extract_root_rpid` | BV、短链、评论链接解析 |
| 落盘 | `sanitize_dirname` / `ensure_output_dir` / `save_view_info_md` / `append_info_md_note` | 目录与 `view.md` |
| 断点 | `save_checkpoint` / `_append_reply_journal` | 原子写；楼中楼 JSONL 增量 |
| 抓取 | `_extract_top_items` / `fetch_root_comments` / `fetch_replies_for_root` / `fetch_all_replies` | 一级评论、置顶、楼中楼 |
| 并集 | `merge_root_comments` / `fetch_roots_with_union` | 时间主池撞上限后补热度池，按 `rpid` 合并 |
| 展示 | `build_reply_tree` / `print_tree` / `*_to_text_lines` | 树形 / 平铺 |
| 重试 | `retry_failed_subreplies` | 失败楼层交互式重试、替换旧数据、追加重试撞上限的 rpid |
| 收尾 | `record_truncation_notes` / `finalize_mode1` / `finalize_mode3` | 截断备注、输出后清理检查点 |
| 输出 | `_output_sort_key` / `output_mode1_mode2` / `output_mode3` | 排序、JSON/TXT、统计 |
| 交互 | `select_*` / `input_*` / `show_summary_and_confirm` | 菜单与确认 |
| 入口 | `parse_args` / `resolve_out_root` / `main` | CLI、输出根目录、主流程 |

## 关键不变量（改代码前必读）

- **`partial` vs `truncated`**：`partial=True`（网络失败或本地 `MAX_PAGES`）→ 中止、不输出、保留检查点；
  `truncated=True`（接口 offset 5000 上限）→ 照常输出并在 `view.md` 标注。
  两者不可混用。
- **检查点清理时机**：模式 1 的一级评论检查点在**全流程结束后**才删；楼中楼检查点必须**输出成功后**才删。
- **置顶评论**：取自 `data.top_replies` 与 `data.top`，按 `rpid` 去重后并入，`is_top=True`，不占 5020 额度。
- **去重**：一级评论、楼中楼、置顶统一按 `rpid`；翻页期间的重排只产生重复，不产生覆盖。
- **抓取排序 ≠ 输出排序**：文件名用抓取标签（`time/hot/reply`），输出顺序由 `output_tag` 决定；
  JSON `sort.crawl` / `sort.output` 记录两者。
- **输出根目录优先级**：`--out` > `BILI_OUT` > 脚本目录 `out/`；相对路径按 cwd 解析。
- **楼中楼续传**：journal 的 `partial` 记录不视为已完成；续传会重取该层并替换旧数据，
  重试结果也回写 journal（同一 rpid 后写覆盖先写）。旧版 journal（无 `partial` 字段）
  仍按已完成处理，但读取时提示；如需重校验须删除 `.jsonl`。
- **并集补池**：只在 `--union`、主池为时间排序、主池 `truncated` 且非 `partial` 时触发；
  合并按 `rpid`，重复项保留主池记录、`is_top` 取或；补池自身失败记录 `hot_partial` 并
  在终端与 `view.md` 警告，不改变主池语义，且保留热度池检查点供重跑续抓。

## 数据契约

JSON 顶层（模式 1/2）：`video`、`generator`、`schema`、`sort`、`stats`、`truncation`、`comments`。
JSON 顶层（模式 3）：`video`、`generator`、`schema`、`root_comment`、`stats`、`replies_flat`、`reply_tree`、`display_mode`、`truncation`。
`truncation`：`root`（一级是否撞 5020）+ `subreply_rpids`（楼中楼撞 2000 的楼层），三模式一致。
`--union` 启用时（模式 1/2）另有 `union`：`applied` / `pools` / `overlap` / `merged` / `skipped`。

TXT 标记：`[一级]` / `[楼中楼]` / `[置顶]`，配图链接前缀 `🖼`。

字段语义见 README「JSON 结构」与字段表；新增字段必须补 README 与测试。

## 待办 / 已知缺口

- 楼中楼截断的联网验收：需单层 >2000 条回复的楼层，样本少见，**暂缓**；
  单测已覆盖 `truncated` 标记、journal 与 JSON `subreply_rpids`。
- C5 partial 续传的真实网络验收（断网/限流复现）未做。
- 模式 1 在数万评论视频上的全量验收未做（耗时不可控）。

## 测试写法

- `import bilicmtcrawl as m`，用 `mock.patch.object` 替换 `request_wbi`、`time.sleep`、`_now_ts_tag`
- 所有落盘用例使用 `tempfile.TemporaryDirectory`，不得指向仓库 `out/`
- 断言要可复现：时间相关一律冻结（如 `return_value='20260101_000000'`）
- 新增用例后跑全量测试，确认总数与 CHANGELOG 记录一致

## 风格

- 中文注释与终端提示；4 空格缩进；模块级常量大写下划线
- 单文件结构，不拆包；新增功能优先复用现有函数，避免重复实现
- 改完代码至少跑一次 `python -m unittest discover -s tests`
