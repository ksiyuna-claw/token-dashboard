# 🦐 Token Dashboard — 全厂AI运营监控面板

## 修改前先读

员工工作状态的原始要求与现行认定办法见[本人、分身和后台程序](docs/decisions/0007-员工工作状态.md)。

额度板块的布局曾因实看效果撤回；改版时对照董事长的原意、撤回原因和当次验证。

[变更说明_20261123_额度板块布局调整.md](<变更说明_20261123_额度板块布局调整.md>) · [CHANGELOG.md](<CHANGELOG.md>)

2026-11-24 补上上述入口，便于追溯设计取舍。以后实质改动在本产品的变更记录中追加日期、原因、验证结果及必要的还原位置。

> 项目说明书（2026-10-11重写：原功能段严重过时且缺区块清单，导致维护者自己都误判过两次——本文件现按「第一信息源」标准维护，**任何功能变动当天必须同步本文件的功能全景段**，规矩同运维SOP「文档同步规矩」段）。

**一句话定位**：OpenClaw全厂多Agent的用量与自动化监控面板——token消耗、供应商额度、邮箱、系统健康、全部定时任务，一个页面看全。

- **现役生产目录**：`/Volumes/ZHITAI/codex_project/token-dashboard/`（2026-11-25 自 `~/.openclaw/workspace/ai_workspace/projects/token-dashboard/` 迁入）
- **维护权属**：**水母 🪼**（Antigravity 侧）牵头主维护与交付；OpenClaw 侧（罗氏虾 / 基围虾）转为只读使用与外围巡检协作方。

## 访问入口

| 入口 | 地址 | 说明 |
|------|------|------|
| 本机 | http://127.0.0.1:18888/ | launchd服务 `com.openclaw.token-dashboard`（KeepAlive常驻） |
| 公网 | https://token-dashboard.crypto-signal.work/ | cloudflared `quant-dashboard` 隧道（与量化看板家族共用，配置在 `~/.cloudflared/config.yml`）。**传输协议=http2（TCP 443）**，2026-10-16 起长期固定：当日家网持续阻断 UDP 7844（QUIC）致整条隧道 530/1033，降级 http2 后恢复且为官方标准处置；**勿切回 quic**（该网络 UDP 长会话不可靠，且显式钉 quic 会关闭自动降级）。根因分析与排障档案：`ai_workspace/tickets/1016-cloudflared隧道修复/` |
| 手机查数 | TG发「查token」 | 触发 `ai_workspace/scripts/token_usage_push.py` 推送（手动口令模式，无自动调度） |

## 功能全景（2026-12-03）

页面顶部有 7 个页卡。运营监控（`#monitor`）为首页，另有额度与费用（`#quota`）、活跃项目（`#projects`）、运维与任务（`#ops`）、审核（`#review`，含文稿审核与审片）、我的提词器（`#teleprompter`）和意见箱（`#suggestions`）。

按住顶部任一页卡，拖到另一页卡上松开，即可移到该位置；其间的页卡依次顺移。拖动时，带名称和角标的页卡浮影跟随指针，蓝线标出插入位置；松开后会短暂提示新的位次。鼠标和触屏均可操作，键盘聚焦页卡后可用 Alt + 左右方向键移动。顺序保存在当前浏览器，同一访问地址刷新后继续沿用。

| 区块（所属页卡） | 内容（代码实锤） | 数据源 |
|------|------|--------|
| 📜 我的提词器 | 粘贴口播稿或导入 TXT。语音跟随支持略过几句或回读附近台词，返回编辑稿件时关闭麦克风，匀速模式按设定速度滚动。拖动阅读红线可以调整高度，底部可以开关。速度、字号和文字栏宽可拖动或点「− / +」微调。点「设重拍点」或按 M 标记当前句，点旁边的返回按钮或按 R 从标记处重拍。支持点句跳转和镜像。 | 当前浏览器记住稿件、重拍点、两种速度、字号、栏宽和红线设置。改稿后可重新标记。普通话在设备内实时识别，首次加载约 50 MB。[打开提词器](https://token-dashboard.crypto-signal.work/#teleprompter) |
| ✅ 审核（[文稿审核与审片](https://token-dashboard.crypto-signal.work/#review)） | 沿用看板登录与 `#review` 入口，顶部拆分为「📝 文稿审核」与「🎬 审片」双子栏。文稿审核将纯口播正文与送审备注分离（备注默认折叠，正文区干净易改），支持精准纯口播字数与时长估算、行级改动对比（Diff）、提交修改、一键「📜 送进提词器」（试讲中不移出待审）及点「✅ 确认定稿」后自动同步进「我的提词器」并退出待审列表回到空态（历史版本完整保留）；审片完整保留原版本切换、视频拖动播放及时间点留言/编辑/删除。 | `~/Library/Application Support/KuangReviewDesk/` 下的 `docs.json`、`teleprompter_script.json`、`videos.json`、MP4 与 `notes.sqlite`（`notes` 与 `doc_revisions` 表） 审片默认打开最近登记的视频，版本列表从新到旧，可手动切换。 |
| 📮 意见箱（[查看意见箱](https://token-dashboard.crypto-signal.work/#suggestions)） | 只读查看待审建议的日期、来源、正文和拟改位置。已审归档按月展开，显示原提案与审定结果。打开页卡或点「刷新意见箱」重新读取。 | 虾厂意见箱的 `待审规则建议.md` 和 `已审归档/YYYY-MM.md` |
| 🦐 虾厂员工（运营监控） | 13 位员工卡片。分别显示本人、分身或后台程序工作、等待审核／云端结果、空闲或状态待确认，保留模型标签+7个tab：主会话/心跳/子代理/Slash/微信Bot/系统/全部 | `/agent-status`（15秒轮询）+ `/sessions-json` |
| OpenClaw 外部调用（运营监控） | 员工卡下方的两个小方块分别显示 🐙 八爪鱼和 🪼 水母。绿色「调用中」表示 OpenClaw 派的任务正在本机执行，灰色「未调用」表示本次采样没有运行中的调用，数据不可用时显示「待确认」。你直接在 Codex、Antigravity 或终端里操作项目不会点亮方块。 | `/agent-status` 的 `delegatedCalls`，随员工卡每 15 秒刷新，按网关父子进程和派活命令识别。 |
| 📦 模型供应商额度（`#quota`） | 自动组 8 张：Codex、Antigravity 本地账号、Antigravity02 副号、智谱、NeuroSpark、RunPod、TikHub、DeepSeek。手动组 4 张：Google Flow 个人积分、Google Gemini API 月账单（用量、抵扣、净费用、调整与税费）、腾讯云余额和月账单、Kimi 会员额度。 | 自动组沿用供应商接口和 Antigravity 官方 CLI 快照。手动组打开时只读本地记录，点击「刷新」才分别读取已登录 Flow 账号面板、BigQuery 导出、腾讯云只读计费接口或 Kimi Coding Plan。 |
| 📦 Hermes 网关健康（运营监控） | 进程状态 + 心跳 + watchdog触发记录 + **TG通道状态四态**（connected ✅绿 / retrying（Xs未恢复）黄 / 冻结 ⚠️红告警醒目 / unknown ❓灰）；纯读展示零探测逻辑，四态判定全在后端 | `/agent-status` 的 `hermesHealth`（新增 `tg_state`/`tg_state_age` 字段，15秒轮询）；同源 watchdog v5.2（30min双信号自愈：进程+心跳+TG状态）读 `~/.hermes/gateway_state.json` |
| 📬 邮箱监控（运营监控） | 未读邮件与今日收件状态；瞬时抖动/重启时保留上次正常数据并 15 秒自动重试，登录过期直报提示 | `email_monitor.py`（系统crontab每30分钟）写 `data/email_status.json` → `/email-status`（2分钟轮询） |
| 🩺 系统健康（运营监控） | **7 卡片**：CPU / 内存 / Swap / 内置磁盘已用 / **ZHITAI 外置盘（容量与挂载状态）** / 负载 1m5m15m / CDP Chrome（含CDP异常警告条） | `/health-json`（30秒轮询） |
| 📂 活跃项目进度（独立页卡 `#projects`） | **（2026-11-25上线）** 只读扫盘展示 ZHITAI `/Volumes/ZHITAI/codex_project/*` 与 OpenClaw `~/.openclaw/workspace/ai_workspace/projects/*` 各项目 `项目状态.md`（兼容标准 6 项头部与旧式纪要回退），支持全部/进行中/待拍板/纪要式/暂停·完结筛选、`🔄 刷新扫盘` 与共享 `待审规则建议.md` 计数徽标 | `/projects-status`（2分钟轮询，`?refresh=1` 强制重扫；后端 `dashboard_projects.py` + 30s TTL 缓存，严格排除 `workspace-xiaohexia`） |
| ⏱ 定时任务（运维与任务 `#ops`） | ① OpenClaw闹钟表（8列；静态字典+前缀规则动态生成，全量用途补全）② **T3 定时任务**（7列；只读扫 `~/.t3/userdata/statev2.sqlite` 的 `scheduled_tasks` 与项目名，支持启用/停用折叠与异常角标）③ 系统crontab ④ LaunchAgent（含 `com.openclaw.*`/`com.shrimp.*`/`local.jgy-*`/`ai.*` 共20项）⑤ 心跳表；**内嵌子块**：Gateway健康+Web前端轮询说明表；另有独立总览页 `/cron` | `/cron-json` 读 `openclaw cron list` + T3 `statev2.sqlite` 等（5分钟轮询） |
| 🖥️ 系统任务（运维与任务 `#ops`） | 16 项现役非 Gateway 衍生定时脚本与 launchd 常驻服务监控（虾厂运维巡检/清理/轮转/云端两层备份/定时重启/周日清理/智泰观察期备份/邮件/聚光萤/语音代理/国学 bot） | `/system-tasks`（15秒轮询） |

额度卡标题左侧的 ⠿ 可拖到同组另一张卡片的左右两侧（或卡片间隙）插入排序，其间卡片依次顺移，拖放时以蓝色竖线标出插入位置；也可以依次点两个 ⠿ 移动位置。桌面排序时 Antigravity 保留宽卡，Gemini 与 Claude/GPT 两组额度左右并排，同组卡片按当前顺序自动均衡分行（避免末尾出现 3+1 孤卡，如 8 张自动卡排为 4 行每行 2 张）。手机上按新顺序单列显示。顺序保存在当前浏览器，可点「恢复默认顺序」还原。

**页面刷新机制**：虾厂状态+系统任务15秒 / 系统健康30秒 / 活跃项目扫盘+邮箱2分钟（邮箱瞬时失败15秒自动重试） / 额度、会话和定时任务约 5 分钟。自动组额度卡只在「额度与费用」页可见时自动查询，切回时补查过期卡片。离开后，已发出的查询可完成，排队及后续的自动查询暂停。页签角标保留上次已查到的结果。额度卡最多同时查 3 张，各自显示最近查询时间，失败保留上次数据与时间，自动组会重试。手动组卡片标明「不会自动刷新 · 需手动刷新」，跨设备共用成功快照，失败后等下一次手动操作。每张卡可手动刷新。Codex、Antigravity、Kimi Coding Plan 和智谱的每个周期统一展示「额度已用」「周期已过」「距恢复」。前两项用等长刻度对照，缺少重置时间时显示「待确认」。Antigravity 保留模型分栏和快照同步时间。缺少快照或快照已满 5 分钟会自动启动官方 agy 更新，多个浏览器共用结果，自动和手动同步均无需发送对话。

Antigravity 本地卡沿用默认账号的 statusLine 快照。Antigravity02 由私有配置 `antigravity_secondary_account` 启用，使用 T3 的 `antigravity_2` 实例和官方 `agy usage --json` 独立查询。每次对照本次 CLI 认证邮箱，成功才更新副号的额度和时间。两张卡分别显示 Gemini 与 Claude/GPT 五小时及周额度的已用百分比。官方确认额度全满且未给出有效重置时间时，显示「暂无恢复倒计时」。

**监控覆盖边界（设计如此，非遗漏）**：dashscope（阿里百炼）只跑ASR/声图不走LLM——不监控；火山ark推理key查不了余额——不监控；硅基流动旧余额端点已废弃——暂不监控。

## 架构

```
token_dashboard_server.py   ← HTTP服务 :18888（launchd常驻，项目目录内）
dashboard_quota.py          ← 供应商发现、60s缓存兜底、各家额度代理与 Antigravity 本地快照适配器
dashboard_projects.py       ← 活跃项目 项目状态.md 只读扫盘解析与待审规则计数
dashboard_activity.py / dashboard_background.py / dashboard_status.py ← 员工工作状态实时采集三件套
dashboard_review.py         ← 统一审核模块：文稿在线改稿提交/历史版本 + 审片版本/分段播放/时间点意见
dashboard_suggestions.py    ← 意见箱待审建议及月度归档的只读解析
主要端点：
  /review/docs               ← 已登记的待审/已审文稿列表（GET，不含本地绝对路径）
  /review/docs/<id>          ← 读取单篇文稿正文与历史版本，或提交修改/确认定稿（GET / POST，台本定稿自动推送提词器）
  /review/teleprompter       ← 读取或推送送进提词器的纯口播定稿（GET / POST，跨设备同步）
  /review/videos             ← 已登记的预览版本
  /review/media/<id>         ← 视频播放和拖动定位（GET / HEAD，支持 Range）
  /review/notes/<id>         ← 读取或提交该版本的时间点意见（GET / POST）
  /suggestion-box            ← 待审建议与已审归档（只读，沿用看板登录）
  /                          ← 主页面（templates/token_dashboard.html，含 7 个页卡）
  /teleprompter/             ← 提词页面与本机识别所需静态资源，源目录为 public/teleprompter/
  /cron                      ← 独立定时任务总览页（cron.html）
  /login /logout             ← 登录/登出（公网访问鉴权）
  /agent-status              ← 虾厂员工状态（15秒轮询）
  /sessions-json             ← 会话数据（代理 openclaw sessions）
  /providers                 ← 供应商列表（按openclaw.json动态）
  GET /quota/<id>            ← 自动组代理查询，手动组只读本地快照
  POST /quota/<id>/refresh   ← 手动组按钮主动查询并保存读数
  POST /quota/antigravity/refresh ← 手动启动无输入的官方 agy；加 ?mode=auto 时先复用未满 5 分钟的快照，仅缺失或过期才启动。最多等 15 秒，未取得新快照时保留旧额度
  /projects-status           ← 活跃项目进度只读扫盘（2分钟轮询，30s缓存，`?refresh=1` 即时重扫）
  /cron-json           ← 定时任务五层数据（cron list+T3 scheduled_tasks+crontab -l+launchctl list+心跳）
  /email-status        ← 邮箱监控状态
  /system-tasks        ← 系统任务（15秒轮询）
  /health-json         ← 系统健康（30秒轮询）
```

token_usage_push.py        ← TG「查token」推送脚本（scripts/目录，手动口令触发）
email_monitor.py           ← 邮件监听（crontab每30分钟）
token_snapshot.json        ← 快照缓存（scripts/目录，断电恢复用）
```

## 快速开始（本厂部署向）

- 服务由 launchd 管理：`launchctl print gui/$(id -u)/com.openclaw.token-dashboard`
- 重启服务：`launchctl kickstart -k gui/$(id -u)/com.openclaw.token-dashboard`
- 日常运维操作/排障：见运维SOP（虾厂工作手册 → references/运维/Token看板系统运维.md）

## Provider 踩坑记录

### Kimi (Moonshot) Coding Plan 额度查询
**2026-06-29 踩坑总结**（🔴 2026-10-11注：这段是宝——当天有人重新挖此端点花了一小时，答案一直在这里）

Kimi 有两套完全独立的 Key 体系，**不可混用**：

| Key 类型 | 格式示例 | 用途 | 余额/额度查询端点 |
|---------|---------|------|------------------|
| **Coding Plan Key** | `sk-kimi-...` (72字符) | Coding/对话/API调用 | `https://api.kimi.com/coding/v1/usages` |
| **Open Platform Key** | `sk-Hik...` (48字符) | 普通API按量付费 | `https://api.moonshot.cn/v1/users/me/balance` |

**关键坑点**：
1. **余额端点必须用 Coding Plan Key**：`api.moonshot.cn` 返回的是普通Open Platform余额，Coding Plan用户永远是0/认证不通
2. **Coding Plan 额度端点**：`api.kimi.com/coding/v1/usages`，返回周额度（7天滚动）+ 5分钟频限 + 加油包余额
3. **历史坑：必须带 User-Agent `KimiCLI/1.6`，否则 401**（2026-10-11实测已放宽，裸curl可通；若再遇401先加UA）
4. **代理配置**：`api.kimi.com` 需走代理（同 DeepSeek/MiniMax）

当前 Kimi 账号已由持有人确认会员过期。Kimi 返回空对象时，卡片显示「会员已过期」及查询时间。有数据时同时兼容旧版计数和新版 usages 比例。

**返回数据示例**：
```json
{
  "usage": {"limit": "100", "used": "22", "remaining": "78", "resetTime": "2026-10-14T00:35:40Z"},
  "limits": [{"window": {"duration": 300, "timeUnit": "TIME_UNIT_MINUTE"}, "detail": {"limit": "100", "used": "7", "remaining": "93"}}],
  "booster_wallet": {"...": "加油包余额"}
}
```

---

## 告警逻辑

| 消耗/时间比 | 状态 |
|------------|------|
| < 0.5 | 🔵 观察中 |
| 0.5 ~ 1.0 | 🟢 安全 |
| 1.0 ~ 1.5 | 🟡 偏快 |
| > 1.5 | 🔴 危险 |
| 100% | 🔴 已停 |

> 周期开始 < 10 分钟内不判断速度，显示 🔵 观察中。

## 依赖

- Python 3.8+
- `openclaw` CLI（需在 PATH 中）
- 访问海外 API 需配置 HTTP 代理

## 外部服务清单

详见 `docs/design/产品说明书.md` 中的「外部服务清单」章节。

当前运行中的外部服务：
- **聚光萤腾讯云服务器** `120.53.15.86` — H5落地页 + API + MongoDB（HTTP）
- **聚光萤 GitHub CI/CD** — `juguangying-mini`（小程序前端）+ `juguangying-landing`（Flask落地页）
- **聚光萤定时采集** — 全量采集(05:00) + RSS资讯采集(每小时)
- **聚光萤健康监测** — 每30分钟远程检测，异常 TG 告警

已下线：
- ⚠️ `ai-film.crypto-signal.work`（2026-07-09 下线，迁至腾讯云）

## License

MIT

## 维护历史（重大维修记录）

### 2026-10-11 文档双升级（匡书记口令「升级迭代一下sop和该项目readme」）
**README重写为项目说明书**（原功能段停在远古版本只写智谱+DeepSeek，定位是模板化部署说明；当日因「定时任务板块存不存在」「Kimi可不可监控」连续误判——知识都在但埋在踩坑记录里、顶部概览从不更新）。同时**运维SOP联动升级**：立文档分工（README=功能第一信息源/SOP=只管操作排障）、架构图补9-07欠账（/cron-json+公网入口）、踩坑第9条（同型再犯复盘）、双同步规矩（功能变动当天README功能全景+SOP操作面任一不动=没同步）。

### 2026-09-11 系统性维修（工单 tickets/0911-看板系统性维修/，commit 53590ce，+252/-117）

**背景**：issue-0295实时状态不准调查（匡书记9-7发现小河虾typing中看板显示无工作）→根因锁定+只读代码审查发现18项问题（docs/research/代码审查_20260911.md）→匡书记拍板系统性维修。实时状态架构改造同日决策**搁置**（职能分家：实时状态以官方Control UI为准，本看板专注成本趋势）。

**修复内容**：
- 🔴 2确认bug：8.2升级删`sessions`表致两处查询必败被静默吞——R1=0183修复（sqlite真源覆盖）复活、R2=定时任务总览「模型」列恢复真值（采纳B1直取session_windows.model列）
- 🟡 11项风险处置：10修1记（Y1重连sync不清状态/Y3 sessionKey维度/Y4-Y5 stale角标/Y6 token重读/Y7-Y9口径与看门狗修正/Y11转义；Y2=Gateway侧限制记录关闭；Y10=0.0.0.0绑定保守不动仅记录）
- 🔵 6项优化：ps快照复用/cron降频/缓存key降维/限流分桶/文案修正/import提级

**效果实测**：运行中任务updatedAt实时跟进（age=22秒，修复前冻结在spawn时刻）；模型列11/41显示真值；服务重启中断<3秒；对焦虾执行审核PASS（0红3黄）含独立实测复核。

**执行插曲**：首轮分身异常中断（跑完零汇报+服务被杀停约20分钟，CEO 01:34手动救活），续接分身干净完成——见运维issue-0318。

**跨天观察**：次日04:00网关重启窗口验证Y1修复效果（CEO认领）。

提词器通过本项目的 `/teleprompter/` 路由读取 `public/teleprompter/`。新工作目录先运行 `python3 ops/prepare_teleprompter.py` 校验或安装语音资源，启动看板后打开 `/#teleprompter`。
