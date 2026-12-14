# Bilibili Comment Crawler

交互式 B 站视频评论爬取脚本。按终端提示依次选择模式、输入参数即可，无需修改代码。

## 功能特性

- 三种模式：全量爬取（一级 + 楼中楼）/ 仅一级评论 / 指定楼层深度爬取
- 三种排序：时间 / 热度 / 回复数
- Wbi 签名鉴权，密钥自动获取并缓存，签名错误自动刷新
- 断点续传：中断后重新运行自动恢复进度
- **自动并入置顶评论**：置顶评论不在接口返回的常规评论列表中，脚本单独抓取并按 `rpid` 去重后并入，标记 `is_top`；模式 1 也会拉取置顶楼层的楼中楼
- 楼中楼拉取失败的楼层可交互式重试
- 模式 3 支持树形 / 时间顺序展示，可连续爬取多个楼层
- 支持纯 BV 号、完整链接、b23.tv 短链接（自动解析）输入
- 模式 3 支持直接粘贴评论区评论链接，自动识别 BV 号与楼主 id（root_rpid）
- **保留评论正文配图**：JSON 输出 `pictures` / `pic_urls`，TXT 正文后追加图片链接，并统计含图评论数与图片总数
- 输出按视频标题自动归档到 `out/<视频标题>/`；输出根目录可用 `--out DIR` / 环境变量 `BILI_OUT` 改；view 接口完整信息存为 `view.md`
- **自动读取本目录 `bilicookie.txt`（单行裸 Cookie），免手动输入；文件缺失时回退手动粘贴**
- **总耗时只统计真实爬取/处理时间**，等待你输入的秒数自动扣除
- 每次输出 JSON + TXT；三种速度预设；Cookie 自动检测；可选 tqdm 进度条

## 版本与兼容性

当前版本 **`4.2.2`**，输出 schema **`2`**：

```bash
python bilicmtcrawl.py --version
# bilicmtcrawl.py 4.2.2 (schema 2)
```

版本规则遵循语义化版本（SemVer）：

| 位 | 何时递增 | 例子 |
|---|---|---|
| MAJOR | 输出契约破坏性变更（输出文件名改名、JSON 字段删除/改名） | `信息.md` → `view.md` |
| MINOR | 新增功能或新增 JSON 字段（向后兼容） | `--sort-by`、`sort` 元信息 |
| PATCH | 缺陷修复、文档、测试 | 输出排序修正 |

- 工具版本单一真源是 `bilicmtcrawl.py` 的 `__version__`；`--version`、JSON 的 `generator.version` 与 git tag 三处必须一致
- JSON 顶层 `schema` 表示输出结构版本，字段增删时递增，与工具版本解耦
- 发布点用 git tag `vX.Y.Z` 标注，版本号不再写进 commit message

## 安装

- Python 3.10+
- 核心依赖：`pip install requests`
- 进度条（可选）：`pip install requests tqdm`

## 快速上手

```bash
python bilicmtcrawl.py
```

按提示依次：选择模式 → 输入 Cookie（或已配置 bilicookie.txt 则自动读取）→ 输入 BVID → 选择排序 → 选择速度 → 确认摘要 → 等待完成。结果保存在脚本同目录的 `out/` 下、按视频标题命名的文件夹中。

输出根目录可配置，优先级 `--out` > 环境变量 `BILI_OUT` > 脚本所在目录的 `out/`（相对路径按当前工作目录解析）：

```bash
python bilicmtcrawl.py --out /sdcard/bili_data    # 指定任意目录
BILI_OUT=./data python bilicmtcrawl.py            # 或用环境变量
python bilicmtcrawl.py --help                     # 查看参数说明
python bilicmtcrawl.py --version                  # 查看版本与输出 schema
python bilicmtcrawl.py --sort-by hot              # 按时间抓取，按热度输出（模式 1/2）
python bilicmtcrawl.py --union                    # 时间池撞 5020 上限时补热度池并合并
```

## 测试

离线单元测试（stdlib `unittest`，无新增依赖；不联网、不读 `bilicookie.txt`、不写入 `out/`）：

```bash
python -m unittest discover -s tests -v
```

覆盖输出根目录解析、目录名清洗与创建、Wbi 签名、评论字段解析、回复树与文本渲染、
检查点与增量日志、view.md、模式 1/2 落盘、Cookie 文件读取等。

## 爬取模式

### 模式 1：全量爬取

一级评论 + 所有楼中楼，数据最完整，适合存档与数据分析，耗时最长。

- 一级评论上限：接口 offset 上限 5000 → 最多 251 页 × 20 条 = 5020 条（置顶评论额外并入，不占此额度；本地 `MAX_PAGES=500` 仅作保护，撞到接口上限时正常输出并标注截断）
- 每楼层楼中楼上限：100 页 × 20 条 = 2000 条
- 失败楼层可在结束后交互式重试

### 模式 2：仅一级评论

只拉一级评论，速度快。适合快速概况、统计用户分布，或查找 `root_rpid` 供模式 3 使用。

### 模式 3：指定楼层深度爬取

输入 `root_rpid` 拉取该楼层全部楼中楼，支持树形 / 时间顺序展示。获取 `root_rpid`：

1. 评论区对目标评论点击“复制链接”，在步骤 3 粘贴，自动识别 BV 号与楼主 id，步骤 4 直接回车
2. 先跑模式 2，在 JSON 中搜索目标用户名，取其 `rpid`（`root=0` 即为根评论）
3. 直接输入纯数字（`comment_root_id=` / `#reply` 锚点 / `root=` 后的数字）

链接识别优先级：`comment_root_id=` → `#reply` → 纯数字。

## 排序方式

| 选项 | 排序 | 文件名短标签 | 说明 |
|---|---|---|---|
| 1 | 时间 (sort=0, nohot=1) | `time` | 最新在前，翻页上限最高，推荐全量 |
| 2 | 热度 (sort=1, nohot=0) | `hot` | 点赞最多在前，翻页有上限 |
| 3 | 回复数 (sort=2, nohot=0) | `reply` | 讨论最热烈在前，翻页有上限 |

> 输出顺序跟随所选排序：时间 → `ctime` 倒序；热度 → `like` 倒序；回复数 → `rcount` 倒序；同值按时间倒序。JSON 与 TXT 顺序一致。
>
> 抓取与输出可分离：`--sort-by hot|reply|time` 让时间排序抓取的结果按热度/回复数输出，文件名仍使用抓取排序标签（便于区分数据来源）。

### 并集补池（`--union`）

B 站单种排序最多翻到 5020 条一级评论。`--union` 让脚本在**时间排序主池撞到上限时**，自动再按热度拉一池，按 `rpid` 合并去重：

- 仅模式 1/2；仅主池为时间排序；仅撞上限时触发（未撞上限不会多发请求）
- 主池网络失败时保持原语义：中止、不输出、保留检查点，不补池
- 输出文件名标签为 `union`；JSON 顶层新增 `union`（每池条数、重叠数、合并后条数）
- 成本：补池最多再发 251 个请求，耗时接近翻倍；热度池同样受 5020 上限约束，合并后仍不等于完整
- 热度池自身未拉完时：终端给出警告、`view.md` 记录备注，并保留热度池检查点，重跑可继续补抓

## Cookie

两种方式任选：

1. **推荐**：将 Cookie 粘贴到脚本同目录的 `bilicookie.txt`（仅一行裸 Cookie，无任何标识），每次运行自动读取，免手动输入
2. 直接运行脚本，在步骤 2 手动粘贴（多行粘贴时连按两次回车结束）

需 B 站登录后的 Cookie，`SESSDATA` 必需（约 30 天有效）。过期后 API 返回 `code=-101`，脚本提示退出。

> 注意：`bilicookie.txt` 含登录凭证，请勿提交到公开仓库（已加入 `.gitignore`）。

## 输出

输出目录自动创建（位于脚本所在目录的 `out/` 下；非法字符替换为 `_`，标题最长 60 字符，为空回退 `BV号_视频`）：

```
./out/<视频标题>/
├── view.md                                        # view 完整信息（概览表格 + 完整原始JSON）
├── comments_{BVID}_{time|hot|reply|union}_{时间戳}.json / .txt  # 模式 1/2（排序短标签）
├── replies_{BVID}_root{rpid}_{tree|flat}_{时间戳}.json / .txt  # 模式 3
├── checkpoint_*.json                              # 断点续传，成功后自动删除
└── checkpoint_*_replies_*.json.jsonl              # 楼中楼增量日志，随检查点一并清理
```

- `view.md` 每次运行覆盖为最新快照；评论文件带时间戳、互不覆盖；检查点按排序固定命名、随进度更新，任务成功后删除
- JSON 为完整结构化数据，TXT 为可读文本；JSON 顶层 `sort` 记录抓取/输出排序（`crawl` / `output`），TXT 头部同时标注两者；`truncation` 记录截断状态；`--union` 时另含 `union` 块
- 评论正文配图：JSON 保留完整图片对象，TXT 在正文后追加 `🖼 图片链接`（仅 URL）
- 置顶评论：JSON 中 `is_top` 为 `true`；TXT 行首以 `[置顶][一级]` 标记；TXT 头部与终端汇总均含置顶条数
- 模式 3 的 JSON 中，`replies_flat` 为扁平列表（不含 `children` 字段），`reply_tree` 为树结构
- 输出根目录：`--out DIR` > `BILI_OUT` > 脚本所在目录/out；相对路径按当前工作目录解析，空值自动忽略；`out/` 与根目录历史产物已加入 `.gitignore`

JSON 结构（模式 1/2）：

```json
{
  "video": {"aid": 123, "bvid": "BV...", "title": "标题"},
  "sort": {"crawl": "time", "output": "hot"},
  "stats": {"total": 1523, "root": 847, "sub": 676, "users": 523,
            "pic_comments": 42, "pic_total": 57, "top": 1},
  "truncation": {"root": false, "subreply_rpids": []},
  "comments": [
    {
      "rpid": 1234567890, "oid": 123, "root": 0, "parent": 0,
      "uname": "用户名", "uid": "12345678", "level": 6,
      "message": "评论内容",
      "pictures": [
        {"img_src": "https://...", "img_width": 1080, "img_height": 1440, "img_size": 123456}
      ],
      "pic_urls": ["https://..."],
      "like": 123, "ctime": 1705312200, "rcount": 5,
      "is_top": false
    }
  ]
}
```

`truncation.root` 为 `true` 表示一级评论撞到单池 5020 条上限；`truncation.subreply_rpids` 列出楼中楼撞到单层 2000 条上限的楼层（模式 3 为该层 rpid）。字段在模式 1/2/3 中均存在。

| 字段 | 含义 |
|---|---|
| rpid | 评论唯一 ID |
| oid | 视频 AID |
| type | 评论区类型，恒为 `1`（视频评论区；`oid` 即视频 AID） |
| root | 根评论 rpid（0 = 一级评论） |
| parent | 被回复评论 rpid（0 = 回复根评论） |
| uname / uid | 用户名 / 用户 UID |
| level | 用户等级 |
| message | 评论内容（JSON 中始终完整） |
| pictures | 评论正文配图原始对象列表（img_src / img_width / img_height / img_size），无图为 `[]` |
| pic_urls | 评论正文纯图片链接列表（协议相对地址 `//` 已补全为 `https:`），无图为 `[]` |
| like | 点赞数 |
| ctime | 发布时间（Unix 时间戳） |
| rcount | 楼中楼回复数（仅一级评论） |
| is_top | 是否为置顶评论（`true` = 置顶；模式 3 恒为 `false`） |

> `stats` 中 `total` 为总评论数、`root` 为一级评论数、`sub` 为楼中楼数、`users` 为按 `uid` 去重后的用户数（uid 为空时回退用户名）、`pic_comments` 为含图评论数、`pic_total` 为图片总数、`top` 为置顶评论数（属 `total`/`root` 的子集，不额外计数）。模式 3 的 JSON/TXT 头部同样含图片统计。

模式 3 的 JSON 顶层为 `video` / `generator` / `schema` / `root_comment` / `stats` / `replies_flat` / `reply_tree` / `display_mode` / `truncation`；`truncation.subreply_rpids` 为该层 rpid（未截断为 `[]`）。

`--union` 时模式 1/2 另有 `union`：`applied` / `pools`（每池 `sort`、`fetched`、`truncated`）/ `overlap` / `merged` / `hot_partial`。`hot_partial=true` 表示热度池自身未拉完，仅用已获取部分参与合并，终端与 `view.md` 均会给出警告，并保留热度池检查点供重跑继续补抓。

## 断点续传

| 阶段 | 检查点文件 | 保存时机 |
|---|---|---|
| 模式 1 一级评论 | `checkpoint_{BVID}_root_{sort}.json` | 每 5 页 |
| 模式 2 一级评论 | `checkpoint_{BVID}_rootonly_{sort}.json` | 每 5 页 |
| 模式 1 楼中楼 | `checkpoint_{BVID}_replies_{sort}.json` + `.json.jsonl` | 每完成一个楼层（增量追加） |

启动时自动检测并恢复；一级评论阶段若网络失败，**立即中止且不输出文件**，检查点保留供重跑续爬；若撞到接口 offset 上限（最多 5020 条一级评论），已抓数据**照常输出**，并在控制台与 `view.md` 标注截断；单层楼中楼超过 2000 条时，同样在控制台与 `view.md` 记录被截断的 rpid；模式 1 的一级评论检查点在**全流程（含楼中楼阶段）结束后**才清理，故在楼中楼阶段中断时该检查点会被保留、重跑直接复用（如需最新的一级评论数据，请先手动删除该检查点文件）；模式 2 的检查点在拉取结束后清理；损坏时自动忽略、从头开始；Ctrl+C 中断可恢复。旧版楼中楼日志（无 `partial` 字段）会给出提示：其中的失败楼层不会被自动重取，如需重新校验请删除对应 `.jsonl` 文件。

## 计时说明

末尾的「总耗时」只统计真实的爬取与处理时间：

- **计入**：网络请求、翻页、重试与退避休眠（这些都属于“真的在跑”）
- **不计入**：等待你键盘输入的时间（如模式 3 爬完后的“是否继续爬取另一个楼层？”、失败重试选择等）
- 口径：`总耗时 = 实际耗时 − 用户输入等待`，由 `timed_input()` 统一累计

## FAQ

- **报错 `No module named 'requests'`**：`pip install requests`
- **Cookie 无效或过期**：重新登录复制，确认包含 `SESSDATA`；或更新 `bilicookie.txt`
- **全量爬取选什么排序**：时间排序，翻页上限最高
- **怎么找 root_rpid**：粘贴评论链接自动识别 / 模式 2 搜 JSON / 手动输入数字
- **中断了怎么办**：直接重跑，自动从检查点恢复
- **评论内容被截断？**：终端显示按“字素簇”安全截断（避免劈开 emoji 与肤色修饰符），TXT 与 JSON 的 `message` 始终完整
- **评论配图在哪？**：JSON 的 `pictures`（完整对象）+ `pic_urls`（纯链接）；TXT 正文后有 `🖼` 链接行
- **置顶评论怎么识别？**：JSON 看 `is_top: true`，TXT 行首有 `[置顶]`；置顶本身是一级评论，模式 1 会继续拉取其楼中楼
- **总耗时为什么比墙钟时间短？**：等你输入的时间已扣除，它只反映真实爬取时间
- **输出的 JSON 文件名里 `time/hot/reply` 是什么**：排序短标签（时间/热度/回复数）
- **Windows 颜色异常**：使用 PowerShell / Windows Terminal / VS Code 终端
- **模式 3 粘贴链接后还要输数字吗**：链接含 `comment_root_id=` 或 `#reply` 时直接回车即可
- **不想每次手动输入 Cookie？**：把 Cookie 存到同目录 `bilicookie.txt`（一行裸 Cookie），自动读取；删除或改名该文件即恢复手动输入

## 交互示例（节选）

```
步骤2：Cookie
  ✅ 已自动读取本目录 bilicookie.txt

步骤3：输入视频BVID
  BVID: https://www.bilibili.com/video/BV1kxuw6iEb2?comment_on=1&comment_root_id=309041328033
  ✅ 识别到: BV1kxuw6iEb2，楼主id: 309041328033

步骤4：输入目标楼层 root_rpid
  💡 已从链接识别到楼主id: 309041328033，直接回车使用
  root_rpid: （直接回车）

步骤5：选择展示方式
  ...

步骤6：爬取速度设置
  ...

阶段A：拉取一级评论...
  第1页 +20条 → 累计20条 (0%)
  一级评论: 4940 条

爬取完成！总评论: 8542 一级: 4940 楼中楼: 3602 用户: 2310人 置顶: 1
  📁 保存目录: /path/to/bilicmtcrawl/out/<视频标题>/
  总耗时: 856秒 (14.3分钟)
```

## 技术细节

| 项目 | 说明 |
|---|---|
| API 端点 | `/x/v2/reply`、`/x/v2/reply/reply`、`/x/v2/reply/detail`、`/x/web-interface/nav`、`/x/web-interface/view` |
| 认证方式 | Wbi 签名（w_rid + wts）+ Cookie（SESSDATA，可经 bilicookie.txt 自动读取） |
| 一级评论上限 | 接口 offset 上限 5000 → 最多 251 页 × 20 条 = 5020 条（置顶评论额外并入，不占此额度；本地 `MAX_PAGES=500` 仅作保护，撞到接口上限时正常输出并标注截断） |
| 楼中楼上限 | 100 页 × 20 条 = 2000 条/楼层 |
| 错误码处理 | 非零 code 视为失败返回 `None`（一级评论翻页的 `-400` 例外：offset 已达上限或消息含 `max offset` 均视为接口到底，不依赖文案）；`-412` 刷新 Wbi 重试；`-509` 退避重试；`-101` 提示退出 |
| 用户统计 | 按 `uid` 去重（空则回退 `uname`） |
| 置顶评论 | 取自 `data.top_replies` 与 `data.top`（`admin`/`upper`），按 `rpid` 去重后并入；`data.replies` 中不含置顶 |
| 评论链接解析 | `comment_root_id=` → `#reply` → 纯数字 |
| 评论配图 | 取自 `content.pictures`，保留原始对象；`//` 相对地址补全为 `https:` |
| Wbi 密钥 | 缓存于 session，签名错误（-412）时自动刷新 |
| 计时 | `总耗时 = 实际耗时 − 用户输入等待`（`timed_input` 累计） |
| 输出目录 | 脚本所在目录的 `out/` 下按视频标题自动命名，view 完整信息存为 `view.md` |
| 输出根目录 | `--out DIR` > `BILI_OUT` > 脚本目录/out（相对路径按 cwd 解析） |
| 输出排序 | `--sort-by time/hot/reply`（模式 1/2）；默认跟随抓取排序，文件名仍用抓取标签 |
| 并集补池 | `--union`（模式 1/2）：时间主池撞 5020 才补热度池，按 `rpid` 合并；文件名标签 `union` |


## 开发与自动化

- 贡献与自动化约定见 [`AGENTS.md`](AGENTS.md)：硬性约束、发版清单、代码地图、关键不变量、测试写法
- 提交边界：只有用户明确指令后才提交；不得擅自提交或 push
- 测试：`python -m unittest discover -s tests`（离线；不联网、不读 Cookie、不写入 `out/`）

请合理使用本脚本，尊重 B 站用户内容及平台规则，设置合理的爬取间隔，避免对服务器造成不必要的压力。
