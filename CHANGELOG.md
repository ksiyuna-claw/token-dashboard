# Token Dashboard 变更日志

## 2026-12-04 定时任务接入 T3 scheduled_tasks

`/cron-json` 新增只读采集 `~/.t3/userdata/statev2.sqlite` 的 `scheduled_tasks` 表（`mode=ro` + 60 秒缓存 + 缺库/缺表安全降级），关联 `projection_projects` 返回所属项目名、中文可读周期、模型与执行状态。运维与任务（`#ops`）新增「🤖 T3 定时任务」折叠区块，支持启用/停用分组折叠与异常汇总到顶部角标。

全量 94 项单元测试通过（含新增 `tests/test_t3_scheduled_tasks.py` 3 项用例）；重启 `com.openclaw.token-dashboard` 后，本机 `/cron-json` 实测返回真实 T3 定时任务「每日一文：你可能不知道的事」（`T3办公室` / `每天 09:00` / `ok`）。

## 2026-12-04 精简两张 Antigravity 额度卡

模型窗口标题去掉重复的「剩余」百分比。两个账号的官方快照均为 Claude/GPT 五小时、周额度已用 0%，重置时间为 Unix 纪元占位值。额度全满、无受限标记且缺少有效重置时间时，合并时间提示为「暂无恢复倒计时」。已有消耗但缺少重置时间时仍显示「待确认」。

本机正式额度页已核对两张卡的四个 Claude/GPT 窗口及 Gemini 倒计时。全量 91 项测试通过。

## 2026-12-03 额度卡支持拖动插队排序与自动均衡分行

额度页卡片拖动从“两卡互换”升级为“插入排序”：拖动卡片左上角 ⠿ 悬停到同组另一张卡片的左/右半区或卡片间隙时，以蓝色竖线标出插入位，松手后插入并使中间卡片依次顺移；依次点选两个 ⠿ 同样改为顺移插入。桌面端自动组按当前卡片顺序动态计算 12 栏宽度，避免末尾出现 3+1 孤卡（当前 8 张自动卡默认及插队后均自动排成 4 行每行 2 卡，第三、四行各两张等宽）。模板每次请求直读盘生效，无需重启服务。全量 91 项单测通过（含新增插队与 2+2 分行 Playwright 用例），并在本机正式页 `http://127.0.0.1:18888/#quota` 实测 1280×900 排版、跨卡插队及 390×844 移动端 0 溢出通过。

## 2026-12-03 Antigravity 两个账号的独立额度卡

本地账号沿用官方状态行。新增 Antigravity02，以官方 CLI 读取 T3 副号的独立额度，核对本次认证邮箱和隔离存储后写入单独快照。两张卡显示各模型组的周与五小时剩余百分比。自动组增至 8 张，手动组 4 张。全量 90 项单测通过。重载后在家中 Mac mini 正式页面验证两张卡分别显示四个窗口，副号手动刷新成功。


## 2026-12-03 运营监控显示 OpenClaw 的两项外部调用

员工卡下方新增八爪鱼和水母两个小方块。看板通过本机进程快照确认 OpenClaw 网关派出的 Codex 或 AGY 任务是否仍在执行，每 15 秒刷新。桌面直接操作同一项目时方块保持「未调用」，采集或刷新失败显示「待确认」。

全量 89 项测试通过。隔离浏览器覆盖调用切换及请求失败，临时本机服务使用真实进程快照，在 1280 和 390 像素宽度下均显示两张「未调用」，无卡片越界。未为验收发起模型调用。12 月 3 日 11:02（北京时间）经批准重载正式看板，本机正式页两张方块均显示「未调用」，与状态接口和同机进程采样一致。

## 2026-12-03 额度卡分为自动与手动两组

额度与费用页的 7 张自动卡在页卡可见时约每 5 分钟查询。Google Flow、Google Gemini API 账单、腾讯云和 Kimi 的 4 张手动卡标注「不会自动刷新 · 需手动刷新」，打开时只读上次记录，点击按钮才查询供应商。失败保留原时间和数据，等待下次手动刷新。已保留原 Flow 余额快照及浏览器原有的组内顺序，拖动和点选可在同组内换位。

全量 87 项测试通过。本机正式服务的浏览器网络记录显示，初次打开只对 4 张手动卡各发一次本地快照 GET；通过浏览器测试时钟跨过两轮 5 分钟并切出切回后，自动组继续发起查询，手动组新增请求为 0。390 像素宽页面无横向溢出。公网验收逐一点了 4 张手动卡；Flow 打开时显示 01:10 的旧记录，点击后更新至 01:19，仍为 1,040 点（北京时间）。

## 2026-12-03 Google Flow 积分余额

额度页增加 Google Flow 卡片。刷新时在已登录的 Chrome 中新开官方首页，核对账号并读取可用点数。最近成功读数和时间保存在本机，可跨服务重启使用。若刷新失败，卡片显示原因并保留上次成功值。沿用可见页自动查询、单卡刷新和排序。

12 月 3 日在 Flow 官方账号面板、本机及公网登录后的额度页均核实为 1,040 点。公网卡片手动刷新后成功时间从 01:07 更新到 01:08（北京时间）。全量 85 项测试通过，含上游失败、零余额、账号不符、快照恢复和前端失败提示。本次验收消耗 0 点。

## 2026-12-02 审片默认打开最新版本

视频按登记顺序从新到旧显示，打开审片时自动载入最近登记的版本及其时间码意见。

## 2026-12-02 提词器语音跟随

识别提示固定占一行，跳读和回读可按附近稿件重新定位。阅读页防止重复启动麦克风会话，返回编辑时沿用原有释放逻辑。

## 2026-12-02 顶部页卡支持拖动排序

按住顶部任一页卡，拖到另一页卡上松开，即可移到该位置；其间的页卡依次顺移。拖动时，带名称和角标的页卡浮影跟随指针，蓝线标出插入位置；松开后会短暂提示新的位次。鼠标和触屏均可操作，键盘聚焦页卡后可用 Alt + 左右方向键移动。顺序保存在当前浏览器，同一访问地址刷新后继续沿用。

## 2026-12-02 审片页卡升级为统一「审核」中心（支持台本/文稿在线改稿提交 + 审片）

- 顶栏「🎬 审片」更名为「✅ 审核」（沿用 `#review` 入口与登录鉴权），页内拆分为「📝 文稿审核」与「🎬 审片」双子栏。
- 后端 `dashboard_review.py` 新增 `GET /review/docs`、`GET /review/docs/<id>` 与 `POST /review/docs/<id>`：从 `KuangReviewDesk/docs.json` 读取已登记的台本/文案/方案等待审文稿（隐藏本地绝对路径），提交修改或确认定稿时以 `base_version` 乐观锁防覆盖，在 `notes.sqlite` 的 `doc_revisions` 表留存版本历史与原始基线，并原子写回运行副本与配置好的 `output_path`（原送审文件只读不覆盖）。
- 前端支持桌面与手机端直接在线改稿、备注默认折叠抽屉（纯正文与备注分离）、精准纯口播字数与时长估算、行级改动对比（Diff）、复制纯口播、还原原稿、历史版本载入，以及新增「📜 送进提词器」按钮（试讲不移出待审）；点击「✅ 确认定稿」时自动从 `docs.json` 移出已定稿条目回到「暂无待审文稿」空态（历史版本完好保留），台本同时经 `GET/POST /review/teleprompter` 自动同步到「我的提词器」（跨电脑/手机同步）；原有审片功能全部兼容保留。
- 全量 80 项测试通过（含 `tests/test_review_docs.py`、`tests/test_teleprompter.py` 与 390×844 移动端 Playwright 实测），`com.openclaw.token-dashboard` 已重载生效，已同步 `README.md`、`Token看板系统运维_SOP.md` 与 `项目状态.md`。

## 2026-12-02 额度卡片换位

额度卡标题左侧的 ⠿ 可拖到另一张卡片上交换位置，也可以依次点两个 ⠿。桌面换位时 Antigravity 保留宽卡，Gemini 与 Claude/GPT 两组额度左右并排，同排卡片随可用宽度调整。手机上按新顺序单列显示。顺序保存在当前浏览器，可点「恢复默认顺序」还原。

## 2026-12-02 Kimi 会员状态与账单排序

账号持有人确认会员已过期。Kimi 查询成功但无额度时显示该状态，重新取得额度后显示用量。Google Gemini 付费 API 提至第三张，腾讯云紧随，Kimi 移至 NeuroSpark 后。

## 2026-12-02 Kimi 额度刷新

区分官方查询成功但没有周期额度与查询失败，支持新版 usages 比例及旧版计数。

## 2026-12-02 周期额度显示

Codex、Antigravity、Kimi 和智谱共用三行显示。每个窗口的已用比例只出现一次，和时间进度用同刻度对照，末行给出距恢复的时长。

## 2026-12-02 提词器静态文件

看板直接提供项目内的提词器页面与语音资源，准备脚本只负责安装与校验资源。手机入口沿用原网址。


## 2026-12-02

- 所有额度卡和供应商列表只在「额度与费用」页可见时自动查询。切到其他页卡或浏览器标签隐藏后，排队的自动查询暂停，返回时补查过期卡片。手动刷新保留，页签角标沿用最近一次查询结果。
- 全量 73 项测试通过，覆盖离开额度页、隐藏浏览器标签及重新可见后补查。本机内置浏览器实测，运营监控页无额度请求，进入额度页自动查询 10 张卡，手动刷新 Codex 只重查该卡。
- 「额度与费用」页可见时，Antigravity 快照缺失或已满 5 分钟会自动通过官方 agy 同步。保留手动刷新；自动同步失败保留旧值和时间，同一台看板上的多个浏览器共用刷新结果。
- 全量 73 项测试通过。重载后在本机内置浏览器只切换到「额度与费用」，未点刷新，AGY 快照从 01:19:26 更新到 01:52:50，页面的 Gemini 周额度剩余从 93.2% 更新到 92.1%。随后单独点击刷新，确认会复用冷却期内的新快照并显示提示。
- 审片页改用带胶片图形的空态卡片，暂无登记视频时可直接检查新版本，读取失败时可原地重试。
- 新增「意见箱」页卡，直接读取现行共享意见箱。待审建议在上方展示，已审记录按月展开并保留审定结果。活跃项目页的待审计数同步切换到改名后的意见箱，并可点击跳转。
- 全量 71 项测试通过。重载后在本机浏览器核对审片空态、意见箱实时读取及归档展开，390 像素宽度下无横向溢出。公网入口正常跳转到看板登录页。
- 额度与费用页逐卡查询和更新，同一页面最多同时查询 3 张卡。每张卡均可单独刷新。查询失败时保留最近有效值和时间，并按卡延迟重试。普通供应商支持 `GET /quota/<id>?refresh=1` 重新向上游查询，三秒内复用刚查询的结果。
- Antigravity 继续读官方 CLI 的 statusLine 快照。卡片突出显示剩余比例、重置时间和上次同步时间。手动刷新走官方 CLI，自动查询只读取本地快照。
- 全量 69 项测试通过。重载后用本机浏览器核对全部 10 张卡，点击 Codex 仅发出该卡的手动刷新请求。点击 Antigravity 后，新快照写出并在页面显示同步成功。

## 2026-12-01

- 为独自拍摄口播时的重来增加一个重拍点。底部「设重拍点」或 M 标记当前句，返回按钮或 R 跳回该句。正在跟读或滚动时直接继续，手动暂停时回到标记处等待，稿末回跳则重新开始。当前稿在同一浏览器可恢复标记，换稿或编辑后重新标记。上一版为 `5983a55`。
- 全量 67 项测试通过。公网登录后用五句普通话合成音频模拟麦克风输入，第 2 句设点，第 4 句按 R，实际识别连续跟完第 2 至第 5 句。匀速模式实测触屏按钮和保留暂停状态，另在内置浏览器核对第 3 句回到第 2 句。

- 根据本人试用反馈，新增可上下拖动的阅读红线及底部开关。速度、字号和居中栏宽保留滑杆，新增逐格加减。匀速模式每次调 1 像素/秒，语音模式每次调 0.05 倍换行速度。稿子排成窄栏时按实际读到的行跟随，改字号或栏宽会保留阅读位置。旧稿、原有速度和镜像设置继续可用。上一版为 `079c0b4`。
- 全量 63 项测试通过，覆盖旧稿和设置恢复、鼠标与模拟触屏拖线、微调步长、两种速度独立生效，以及横竖屏切换后同一句仍在红线处。公网登录后，在 390 × 844 的 Chrome 窗口中用 EP001 前约 25 秒音频模拟麦克风输入，第 3 句放大字号并收窄栏宽，提词器依次跟到了全部 10 句。

- 新增「我的提词器」。匡书记录口播时需要按实际说出的词跟稿，也需要独立的可调速滚动。语音模式在浏览器里识别普通话并与附近台词对齐，匀速模式只按设定速度滚动。台本和显示设置保存在当前浏览器，音频只经过实时识别缓冲区。
- 用 EP001 前约 25 秒音频在独立 Chrome 中走实际麦克风输入链路，连续跟到 10/10 句。另在相同音频中插入停顿、题外话并重说上一句，确认提词位置保留、回稿后继续。匀速模式回归测试覆盖两档实测速率、暂停及稿末，核对麦克风打开次数和模型资源请求均为零。
- 内置浏览器已核对两种模式的入口。公网用既有看板账号正常登录，在 390 × 844 的 Chrome 窗口中验证滚动、模式切换、普通话模型下载与麦克风启动。全量 59 项测试通过。
- 提词器静态源在 `public/teleprompter/`，`ops/prepare_teleprompter.py` 校验并安装指定版本的识别资源。现役看板按请求读取首页，静态入口沿用其已有文件服务。变更前的首页可从 `9aac5e5:templates/token_dashboard.html` 查回；撤回本功能时移除对应页卡及其专用静态入口即可。

- 审片意见支持原位编辑、取消和确认删除，兼容既有留言；保存时核对版本、时间和原文，避免覆盖另一设备的新修改。浏览器实测临时意见从编辑到删除，既有六条意见保留。

- 新增「审片」页卡。匡书记希望在手机上看口播、标出要改的那句话，沿用看板的登录与公网入口。首个登记版本为 EP001 原片预览。
- 公网手机尺寸浏览器完成登录、视频播放、42 秒处写入意见、刷新后点击时间码回看。未登录访问视频返回 302，登录后字节范围读取返回 206。现有 57 项测试通过。

## 2026-11-30

- Antigravity 额度刷新改为在独立伪终端打开官方 agy，等待 statusLine 写出有效的新快照后自动关闭。超时或提前退出时保留上次额度，仅成功刷新进入 15 秒冷却。

## 2026-11-29

- **修正 Google Gemini 账单卡片分项口径与状态标签（水母 🪼，按董事长交办执行）**：
  1. **BigQuery 分项聚合修正（`dashboard_quota.py`）**：`fetch_gcp_billing()` 不再将整张表所有 `cost_type` 混加为「本月消耗」，改为严格按 `service.description = 'Gemini API' AND cost_type = 'regular'` 统计 `apiGross`（API 使用费）、`apiCredits`（促销赠金 `apiPromoCredits` + 折扣 `apiDiscountCredits`）与 `apiNet`（API 净费用，近零浮点误差归一为 `+0.0`），并单独按 `cost_type = 'adjustment'` 与 `cost_type = 'tax'` 输出 `billAdjustment`、`billTax` 与 `invoiceMonth`（保留旧字段别名指向 API 口径，不混入调整与税费）。
  2. **前端卡片改版与去除推断标签（`templates/token_dashboard.html`）**：Google Gemini 卡片清晰分列 `Gemini API 使用费（JPY）`、`赠金与折扣抵扣`（附 `促销赠金 ... + 折扣 ...` 明细）、`API 净费用`、`账单调整（非 API）` 与 `税费`；彻底移除仅凭账单净额推断的「已扣预付」标签，底部注明「非 API 项单列 · 付款状态以真实凭证为准」，全额抵扣时显示「赠金与折扣全额抵扣」。
  3. **单测与防漂移加固（`tests/test_gcp_billing.py`、`tests/test_quota_page.py`）**：更新 BigQuery SQL 分项断言与 11 月实账验证用例；顺手将 `test_quota_page.py` 中写死的 `2026-12-03T00:00:00Z` 改为相对当前时间的动态 ISO 时间，消除跨天漂移。
  4. **验证**：`py_compile` + `node --check` 通过；`templates/token_dashboard.html` 与 `dashboard_quota.py` 零处残留 `已扣预付`；`unittest` **57/57** 全量通过（`6.067s`）；`launchctl kickstart -k` 重载服务（PID `19674`）后 `curl /quota/google_billing` 返回 `apiGross=138.6769`、`apiCredits=138.6769`（`apiPromoCredits=128.8207`、`apiDiscountCredits=9.8562`）、`apiNet=0.0`、`billAdjustment=727.0`、`billTax=73.0`；内置浏览器 `1280×900` 实测 `http://127.0.0.1:18888/#quota` 显 `¥138.68` / `-¥138.68`（`促销赠金 ¥128.82 + 折扣 ¥9.86`）/ `¥0.00` / `¥727.00` / `¥73.00` / `赠金与折扣全额抵扣`、无「已扣预付」、第 3 行双卡同宽 `523px` 同高 `285px` 对齐无溢出、0 控制台错误。
  5. **回滚**：`git revert <commit>` 后 `launchctl kickstart -k "gui/$(id -u)/com.openclaw.token-dashboard"`。

## 2026-11-27

- **拆出「💳 额度与费用」独立页卡（4 页卡架构）+ 接入腾讯云纯只读实时余额/账单与 10 卡全满排（水母 🪼，经董事长授权执行）**：
  1. **顶层 4 页卡拆分（`templates/token_dashboard.html`）**：将「📦 模型供应商额度」从 `📊 运营监控` 独立迁出至第 2 页卡 **`💳 额度与费用`**（`#quota`），形成 `📊 运营监控` / `💳 额度与费用` / `📂 活跃项目` / `⚙️ 运维与任务` 4 页卡体系；新增跨页卡角标 `#pageBadgeQuota`，自动透传 `danger` / `stopped` 额度告警数（`⚠️N`，不因 DeepSeek 0 元误报红）。
  2. **腾讯云纯只读子用户与零依赖 TC3 适配器（`dashboard_quota.py`）**：在腾讯云 CAM 新建仅「编程访问」子用户 `token-dashboard-billing-ro`，仅绑只读预设 `QcloudFinanceBillReadOnlyAccess` 与纯只读自定义策略 `TokenDashboardBalanceReadOnly`（仅 `finance:DescribeAccountBalance`，**零 `finance:trade` 支付权限**）；密钥写入 `.gitignore` 屏蔽的 `config.json`（`chmod 600`）。后端以纯 Python 标准库 TC3-HMAC-SHA256 实现 `fetch_tencent_billing()`（300s 缓存 + 旧缓存兜底，国内直连不走代理），同步抓实时现金余额（分转元）、本月实付账单、本月成本及 Top 产品分项（余额无权限时亦优雅降级只读账单）。
  3. **10 卡 12 列 4 行齐整满排**：新增 `.card-half`（`span 6`），当 `google_billing` 与 `tencent_billing` 并存时自动组成第 3 行 `6+6` 云账单双卡，底行 `RunPod + TikHub + DeepSeek` 回归 `4+4+4` 三卡齐底（4 行全 12/12 满格，窄屏 `<= 900px` 自动单列）。
  4. **验证**：`py_compile` + `node --check` 通过；`unittest` **57/57** 全量通过（`7.092s`，含新建 [test_tencent_billing.py](tests/test_tencent_billing.py) 与 [test_quota_page.py](tests/test_quota_page.py) 10 卡布局/两态/XSS 测试）；重载服务（PID `49914`）后 `curl /providers`（10 家、无密钥泄露）与 `/quota/tencent_billing`（HTTP 200，`balanceCny=35.3`、`monthCost=12.98`）通过；Headless Chrome（Playwright）实测 live `http://127.0.0.1:18888/` 全 10 卡几何位置齐整（第 3 行 Google Gemini 首张 BigQuery 表亦已自动就位显 `$0.00 赠金覆盖`，腾讯云显 `¥35.30 余额实时`，两卡同宽 `523px` 同高 `184px`）、无横向溢出、0 页面报错。
  5. **回滚**：移除 `config.json` 的 `tencent_billing` 键或 `git revert <commit>` 后 `launchctl kickstart -k "gui/$(id -u)/com.openclaw.token-dashboard"`。

- **接入 Google Gemini（付费 API）BigQuery 账单卡片 + 供应商 12 列网格齐整排版（水母 🪼，经董事长授权执行）**：
  1. **只读秘钥落盘与隔离**：将 GCP 控制台生成的最小权限只读服务账号秘钥规范重命名为 `data/gcp_billing_sa.json`（`chmod 600`），核验 `.gitignore`（`data/`）屏蔽不入库。
  2. **零新增依赖 BigQuery 适配器（`dashboard_quota.py`）**：复用本机既有 `cryptography` + 标准库直签 RS256 JWT 获取 `bigquery.readonly` 短时 token（经本地代理访问），新增 `fetch_gcp_billing()`（600s 缓存 + 旧缓存兜底）与 `get_providers()` 自动发现（支持 `config.json` 可选 `gcp_billing.sa_path`/`dataset` 覆盖）。无账单表时返回 `waiting_first_export`（HTTP 200）；出账后自动聚合本月原价消耗、赠金抵扣（`monthCredits`）、净扣费及今日消耗。
  3. **12 列网格与 4 列底行排版（`templates/token_dashboard.html`）**：`#providerGrid` 升级为 12 列网格，第 1 行 `Codex(4) + Antigravity(8)`、第 2 行 `Kimi(4) + 智谱(4) + NeuroSpark(4)`、第 3 行 `Google Gemini(3) + RunPod(3) + TikHub(3) + DeepSeek(3)`（`.card-quarter`，宽 `254.5px`、等高 `165px`），9 张卡严丝合缝满排无孤卡；窄屏 `<= 900px` 自动退回单列。
  4. **验证**：`py_compile` + `node --check` 通过；`unittest` **54/54** 全量通过（`6.019s`，含新建 [test_gcp_billing.py](tests/test_gcp_billing.py) 3 项及 [test_quota_page.py](tests/test_quota_page.py) 9 卡 4 列底行 + 出账前后两态 + XSS 测试）；重载服务（PID `85743`）后 `curl /providers`（9 家、HTTP 200）与 `/quota/google_billing`（HTTP 200、`waiting_first_export`）通过；内置浏览器 `1280×900` 实测 9 卡几何位置对齐、无折行截断、0 报错（21 请求全 200）。
  5. **回滚**：移除 `data/gcp_billing_sa.json` 或 `git revert <commit>` 后 `launchctl kickstart -k "gui/$(id -u)/com.openclaw.token-dashboard"`。

- **📦 模型供应商额度布局优化：Antigravity 升级「跨 2 列双栏宽卡」（水母 🪼，经董事长拍板执行）**：
  1. **背景与依据**：参照 [11-23 额度板块布局规范](变更说明_20261123_额度板块布局调整.md)（Codex 首、DeepSeek 尾、不硬挤压缩），`Claude/GPT 周额度` 启用后 Antigravity 卡片出现 4 条完整进度条，单列竖排拉高整行且第 3 行右下角留空 1 格。
  2. **跨 2 列双栏改造**：`templates/token_dashboard.html` 新增 `.card-wide`（`grid-column: span 2`）与 `.ag-cols` 双栏网格（窄屏 `<= 900px` 自动退回单列堆叠）；抽出 `renderQuotaRows()` 复用行渲染逻辑，改造 `renderAntigravityCard()` 固定左列显示 `Gemini`（5h + 周）、右列显示 `Claude/GPT`（5h + 周，不再因 0% 折叠造成高度抖动），8 张卡在桌面端排成齐整的 **3×3 满格**（第 1 行 `Codex + Antigravity 宽卡` 高 `257.5px`、第 2 行 `Kimi + 智谱 + NeuroSpark` 高 `252px`、第 3 行 `RunPod + TikHub + DeepSeek` 高 `165px`）。
  3. **验证**：`node --check` 与 `py_compile` 通过；`unittest` **50/50** 全量通过（`5.073s`，含 [test_quota_page.py](tests/test_quota_page.py) `card-wide` 与 `.ag-cols` 左右并排断言）；`launchctl kickstart -k` 重载后（PID `5987`），内置浏览器 `1280x900` 实测 8 卡 bounding box 与最终截图齐整无溢出、0 控制台/网络报错。
  4. **回滚**：`git revert <commit>` 后 `launchctl kickstart -k "gui/$(id -u)/com.openclaw.token-dashboard"`。

## 2026-11-26

- **联动「虾厂运维系统」P3 切换：云端备份调至 `07:30` 并下线致泰本地备份任务**：
  1. `_crontab_purpose()` 与 `DEFAULT_SYSTEM_TASKS` 更新 `cloud_backup.sh` 为 `每日07:30`，标注 `openclaw-backup/backup.sh` 已停用并从现役系统任务名单移除（16 项 → 15 项）。
  2. 更新 `tests/test_dashboard_quota.py` 对应断言并经 `launchctl kickstart -k` 重载生效。

- **联动「虾厂运维系统」整合迁入致泰，修正 `/cron` 标注与系统任务栏名单**：
  1. **`_crontab_purpose()` 分支修正**：`token_dashboard_server.py` 新增 `cloud_backup.sh` 专用分支（`[虾厂运维] 云端两层备份（GitHub新仓 + 腾讯云COS加密，每天08:20）`），并将原 `backup.sh or zhitai` 宽松匹配收紧为 `openclaw-backup/backup.sh`（标注观察期暂留），修复云端备份和致泰新路径串标为“智泰硬盘全量备份”的问题。
  2. **`DEFAULT_SYSTEM_TASKS` 全量对齐**：补齐 `虾厂运维·云端两层备份`、`虾厂运维·Gateway定时重启`、`虾厂运维·周日session清理`，收紧 `智泰硬盘全量备份` 匹配规则为 `openclaw-backup/backup.sh`（标注观察期），统一运维条目归属为 `虾厂运维`（共 16 项），同步更新 `README.md`。
  3. **单测扩展与验证**：`tests/test_dashboard_quota.py` 新增致泰新路径及云端/致泰备份区分断言；`py_compile` 通过，`unittest` **50/50** 全量通过（4.809s）。22:04 经董事长批准执行 `launchctl kickstart -k` 重载生效（PID `85050` → `87188`，`:18888` HTTP 200），实测 `/system-tasks` 16 项、`/cron-json` 21 条零空白用途、`/projects-status?refresh=1` 状态与新归档同步准确。

- **修复 Antigravity「🔄 刷新」竞态未写盘却误报成功且锁死冷却（水母 🪼，经董事长批准执行）**：
  1. **根因**：`~/.gemini/antigravity-cli/log/cli-20261126_001328.log` 实证 `agy models` 会在后台刚发起 `doRefreshQuota` 后 0.8ms 内触发 `Language server shutting down` 退出（`rc=0`）导致 `statusLine` 来不及写盘；旧版 `refresh_antigravity_snapshot()` 只判退出码 `0` 不核对 `updatedAt`，导致界面误报同步成功、锁 15s 冷却却仍显「快照 · 2小时前」。
  2. **后端真值核验与自动重试**：`dashboard_quota.py` 新增 `_read_snapshot_stamp()` 与 `_snapshot_advanced()`，调用 `agy models`（显式传 `stdin=subprocess.DEVNULL`）前先记旧时间戳，退出后最多短等 `0.5s` 校验是否写盘；若撞上退出竞态未更新，单次点击内自动补跑（最多 3 轮）。返回新增 `snapshotUpdated` / `attempts`；**仅当快照确实推进时才进入 15s 冷却**，未落盘不锁冷却。
  3. **前端诚实提示**：`templates/token_dashboard.html` 的 `refreshAntigravityQuota()` 在 `snapshotUpdated === false` 时明确黄字提示 `⚠️ agy 退出过快未完成写盘，请再点一次刷新`，不再假报绿色成功。
  4. **验证**：`py_compile` + `node --check` 通过；`unittest` **50/50** 全部通过（4.431s，含竞态重试/不误锁冷却单测与 Playwright UI 断言）；重启服务（PID `85050`）后 `curl POST /quota/antigravity/refresh`（HTTP 200、`attempts=1`、`ageSec=0`）将陈旧 2 小时快照即时更新；内置浏览器点击 `🔄 刷新` 实测于第 3 轮自动重试命中更新（`attempts=3`、HTTP 200、`64.5%`→`68.5%`、`41.4%`→`43.2%`、`快照 · 刚刚`、`✅ 已实时同步最新余量`），0 报错。

- **3 页卡重构、ZHITAI 外置盘监控、邮箱容错与定时/系统任务全量补齐（水母 🪼，经董事长批准执行）**：
  1. **顶层 3 页卡与移除过时「📊 总览」**：`templates/token_dashboard.html` 顶栏升级为 `📊 运营监控` / `📂 活跃项目` / `⚙️ 运维与任务` 三页卡（支持 `#monitor` / `#projects` / `#ops` Hash 切换及跨页卡角标异常透传）；将「⏱ 定时任务」与「🖥️ 系统任务」迁入 `⚙️ 运维与任务` 独立页卡，并移除信息重复且口径失真的「📊 总览」6 卡片。
  2. **ZHITAI 外置盘监控**：`token_dashboard_server.py` 的 `_get_system_health()` 新增 `/Volumes/ZHITAI` 挂载与已用比例/剩余空间采集，前端「🩺 系统健康」新增 `ZHITAI 外置盘` 卡片（未挂载直接红字告警）。
  3. **邮箱状态容错与 15s 自动重试**：`fetchEmailStatus()` 增加登录重定向与 `content-type` 校验；遇重启或网络抖动时保留上次正常数据并在摘要区黄字提示 `⚠️ 暂时失联，15秒后自动重试`，避免瞬间红条误报。
  4. **定时任务 / 系统任务全量清洗补齐**：补全 OpenClaw 定时任务 4 项启用 + 6 项历史停用空白用途（并清理 `Git自动备份` 过时灰度字样）；补齐 Crontab `prune_session_heads.py` 用途并修正 `backup.sh` 调度时间说明为 `07:30`；`_get_launch_agents()` 补扫 `com.shrimp.*` 与 `local.jgy-*` 5 个缺失 plist 并补全 `ai.openclaw.heima-site` 等全部 20 项 LaunchAgent 用途；`DEFAULT_SYSTEM_TASKS` 移除已停用的 `Twitter KOL监控`，补入 `智泰硬盘全量备份`、`聚光萤`（云端监控/站点/深度补证/线上互动）、`智谱语音转写代理` 等 13 项现役定时与常驻服务。
  5. **验证**：`py_compile` + `node --check` 通过；`unittest` **49/49** 全部通过（3.086s）；重启服务后实测 `/health-json`、`zhitai_pct=31%`、`/cron-json` 全量启用项/LaunchAgent 零空白用途、`/system-tasks` 13 项正常捕捉 5 个常驻服务；内置浏览器实测 3 页卡切换、总览移除、全部展开表零「未标注」与 18 个 HTTP 200 请求、0 报错。
  6. **回滚**：`git revert <commit>` 后 `launchctl kickstart -k "gui/$(id -u)/com.openclaw.token-dashboard"`。

## 2026-11-25

- **活跃项目独立页卡切换 + Antigravity 实时刷新余量（水母 🪼）**：
  1. **顶层双页卡切换**：`templates/token_dashboard.html` 顶部新增 `📊 运营监控` / `📂 活跃项目` 切换页卡（支持 `#monitor` / `#projects` URL Hash）；将「📂 活跃项目进度」迁入独立页卡全量展示，主监控页恢复紧凑；活跃项目页卡右上角增加 `🔄 刷新扫盘`（调用 `/projects-status?refresh=1` 绕过 30s 缓存即时扫盘）。
  2. **Antigravity 实时刷新快照**：`dashboard_quota.py` 新增 `refresh_antigravity_snapshot()`（单飞锁 + 15s 冷却 + 15s 超时保护），通过官方只读零对话子命令 `agy models` 触发 `statusLine` 钩子即时写入最新余量至 `data/antigravity_quota.json`；`token_dashboard_server.py` 新增需鉴权的 `POST /quota/antigravity/refresh`；前端 `🔄 刷新` 按钮点击后实时同步并更新余量与新鲜度标签。顺手修复 `renderQuotaCard()` 倒计时已过期窗口偶现 `已恢复 恢复` 重复字样。
  3. **验证**：`py_compile` + `node --check` 通过；`unittest` **47/47** 全部通过（含新增后端刷新/冷却/鉴权单测及 Playwright 双页卡与刷新测试）；重启后内置浏览器实测 `POST /quota/antigravity/refresh` 返回 `HTTP 200`（`ageSec: 0`、实时余量 `33.7%`→`34.4%` 并提示「✅ 已实时同步最新余量」），`📂 活跃项目` 页卡全量 10 卡无重叠、筛选与即时扫盘正常、0 控制台/网络报错。

- **Antigravity 卡片新增合规「🔄 刷新」按钮 + 同步基围虾 `MEMORY.md`（水母 🪼）**：
  1. **前端手动刷新**：`templates/token_dashboard.html` 为 `renderQuotaCard()` / `renderNoQuota()` 新增可选右上角操作区，并在 Antigravity 卡片右上角增加 `🔄 刷新` 按钮（`refreshAntigravityQuota()`）。点击后立即绕过浏览器缓存请求 `/quota/antigravity?t=<ts>` 重读本地脱敏快照 `data/antigravity_quota.json` 并局部替换卡片 DOM；若快照时间戳已更新显示「✅ 已读取最新快照」，未变化则诚实提示「快照未变化（需在终端运行一次 agy 同步最新余量）」。**全程零调用 `agy`、零碰 Google OAuth 与内部端口**。
  2. **OpenClaw 侧残余记忆同步**：将 `/Users/kuangsiyu/.openclaw/workspace-jiweixia/MEMORY.md` 中过期的看板路径与交接前状态备注全部更新为 `/Volumes/ZHITAI/codex_project/token-dashboard/`。
  3. **验证**：`node --check` 通过；`unittest` **45/45** 通过（含扩展的 `test_quota_page.py` 刷新状态与 XSS 断言）；重启后内置浏览器实测点击「🔄 刷新」触发 HTTP 200 并干净显示提示语，0 报错。

- **新增「📂 活跃项目进度」只读扫盘板块（水母 🪼，第二阶段交付）**：
  1. **只读扫盘模块 `dashboard_projects.py`**：扫描 `/Volumes/ZHITAI/codex_project/*` 与 `~/.openclaw/workspace/ai_workspace/projects/*` 一级子目录下的 `项目状态.md`（支持 `config.json` 的 `project_scan_roots` 覆盖），兼容《共同记忆与收工落盘规范.md》标准 6 项头部与现有旧式纪要回退解析（倒序/正序/初始化标题与顶部更新段），并统计 `/Volumes/ZHITAI/codex_project/虾厂共同记忆/待审规则建议.md` 待审条数（过滤示例行）；严格排除 `workspace-xiaohexia`、隐藏目录及归档/临时目录。
  2. **服务端与前端**：`token_dashboard_server.py` 新增 `@cached(30)` 的 `/projects-status` 只读端点；`templates/token_dashboard.html` 在「模型供应商额度」之后新增「📂 活跃项目进度」双列网格区块，支持「全部 / 进行中 / 待拍板 / 纪要式 / 暂停·完结」筛选、默认 6 张折叠展开切换（跨 2 分钟轮询保持状态）及全字段 `mEsc()` 转义。
  3. **文档双同步**：同步更新 `README.md`、`CHANGELOG.md`、`Token看板系统运维_SOP.md` 与 `项目状态.md`。
  4. **验证**：`py_compile` + `node --check` 通过；`unittest` **45/45** 全部通过（含新增 6 项单测与 Playwright UI 测试）；重启 `com.openclaw.token-dashboard` 后实测 `/projects-status` 返回 10 个真实项目（2 进行中 + 8 纪要式，待审规则 0 条），内置浏览器实测筛选/展开/收起交互与 0 报错通过。
  5. **回滚**：`git revert <commit>` 后 `launchctl kickstart -k "gui/$(id -u)/com.openclaw.token-dashboard"`。

- **生产运行目录迁移至 `/Volumes/ZHITAI/codex_project/token-dashboard/` 并交接水母 🪼 主维护（经董事长批准执行）**：
  1. **4 处生产路径切换**：
     - `~/Library/LaunchAgents/com.openclaw.token-dashboard.plist` 的 `WorkingDirectory` 切换至 `/Volumes/ZHITAI/codex_project/token-dashboard`（服务标签 `com.openclaw.token-dashboard`、端口 `18888`、日志目录 `~/.openclaw/logs/token-dashboard/` 与跨项目密码源 `_AUTH_ENV_PATH` 均保持不变）；
     - 系统 `crontab` 每 30 分钟邮件监听任务切换至 `/Volumes/ZHITAI/codex_project/token-dashboard/email_monitor.py`；
     - `~/.gemini/antigravity-cli/quota_snapshot_statusline.py` 的 `DEFAULT_SNAPSHOT_PATH` 切换至 `/Volumes/ZHITAI/codex_project/token-dashboard/data/antigravity_quota.json`；
     - `token_dashboard_server.py` 的 `_TD_DATA_DIR` 改为 `os.path.join(_PROJECT_DIR, 'data')`，并补单测校验动态数据目录与快照路径。
  2. **实时数据与安全兜底**：停服后增量覆盖同步 `data/` 下 4 份状态文件（`email_state.json`、`email_status.json`、`antigravity_quota.json`、`system_tasks_state.json`）至新目录；`.gitignore` 补充 `TMP/`、`ops/handover_*/`、`新对话引导词-*.txt`（确保密钥 `config.json`、`email_monitor.py`、`data/` 与交接原始回执不入库）。
  3. **文档双同步与旧目录停用**：同步更新 `README.md`、`CHANGELOG.md`、`Token看板系统运维_SOP.md`、`workspace-jiweixia/AGENTS.md`、`ai_workspace/scripts/README.md` 与 `项目状态.md`；旧目录已安全移入 `~/.Trash/token-dashboard-retired-20261125`。
  4. **验证**：`py_compile` + `unittest` 39/39 全量通过；`lsof` 确认进程 `cwd` 已切换至 `/Volumes/ZHITAI/codex_project/token-dashboard`；本机 `:18888` 全端点、内置浏览器 7 区块实测（0 报错）及公网 `https://token-dashboard.crypto-signal.work/login`（HTTP 200）在旧目录移入废纸篓前后均验证通过。
  5. **回滚**：从 `~/.Trash/token-dashboard-retired-20261125` 还原旧目录并恢复 `plist` / `crontab` / `quota_snapshot_statusline.py` 路径后 `launchctl bootout` + `bootstrap`。

- **新增 Antigravity 套餐消耗卡片 + 代码优化重构（水母 🪼，经董事长批准执行）**：
  1. **Antigravity 套餐接入（合规松耦合方案）**：配置官方 Antigravity CLI `statusLine` 脱敏快照脚本 `~/.gemini/antigravity-cli/quota_snapshot_statusline.py`（于 `~/.gemini/antigravity-cli/settings.json` 启用 `stack_with_default: true`），在 `agy` 运行时原子写入 `data/antigravity_quota.json`（剥离邮箱/路径等 PII，空 quota 不覆写旧有效快照）；看板后端新增纯只读适配器，绝不读取 Google OAuth、绝不调用 `agy`、绝不探测内部端口。前端紧挨 Codex 排第 2 位，复用 `renderQuotaCard()` 展示各配额桶已用比例/倒计时/AI Credits 余额及快照新鲜度标签（若尚无快照则提示打开一次 `agy` 自动同步）。
  2. **模块化重构**：将原 `token_dashboard_server.py` 中 5 套重复的额度代理与 60s 缓存兜底逻辑抽离至独立模块 `dashboard_quota.py`（含通用 `QuotaCache`、`get_providers()`、`fetch_quota()`），`config.json` 合并为单次读取；保留 `token_dashboard_server.py` 原有模块级别名兼容；未触碰员工工作状态三件套（`dashboard_activity.py` / `dashboard_background.py` / `dashboard_status.py`）。
  3. **缺陷与安全修复**：
     - 补全前端 `:root` 缺失的 `--fg` / `--orange` CSS 变量；
     - 移除重复分叉且漏掉 `linxia`（磷虾）的 `AGENT_CRON_NAMES`，统一复用 `AGENT_NAMES`；
     - 清理 `_get_openclaw_cron()` 重复的 `@cached(60)` 装饰器及 `/email-status` 死赋值；
     - `_hermes_health()` 复用 `_ps_snapshot()`，`_get_system_health()` 合并两次 `ps` 为单次调用；
     - `do_GET`/`do_POST` 使用 `urlsplit` 剥离 query string，JSON 端点统一收口到带 `Content-Length` 与 `BrokenPipeError` 保护的 `_send_json()`；
     - 补齐 `renderQuotaCard` / `renderNoQuota` / 定时任务 / 健康告警 / 邮箱与系统任务报错处的 `mEsc()` HTML 转义与进度条 `0~100%` 限幅。
  4. **验证**：`py_compile` + `node --check` 通过；`unittest` 37/37 全部通过（含原有 27 项员工状态回归 + 新增 10 项配额/路由/Playwright 前端测试）；重启 `com.openclaw.token-dashboard` 后本机 `/providers`（8 卡）、`/quota/antigravity`、`/quota/codex`、`/agent-status`、`/health-json`、`/system-tasks?t=1`、公网 `/login`（HTTP 200）及内置浏览器实看全部正常、控制台零报错。
  5. **回滚**：执行 `git revert <commit>`（并按需禁用 `~/.gemini/antigravity-cli/settings.json` 中的 `statusLine`）后 `launchctl kickstart -k "gui/$(id -u)/com.openclaw.token-dashboard"`。

## 2026-11-24

员工工作状态改为核对网关活动名单、本人或分身的后台程序，以及原单的审核或云端记录。原来的时间窗口会漏掉长任务，也会把已结束的工作点亮。[设计及代码入口](docs/decisions/0007-员工工作状态.md) · [验证、正式服务与还原位置](</Volumes/ZHITAI/codex_project/八爪鱼总裁办公室/Token看板工作状态维修-20261124/验收.md>)。

模型缩写带版本号（基围虾，匡书记 01:32 同意）。原因：缩写显示里 glm-5.4 与 glm-5.3 同显「GLM」，分不清版本。改动：`modelAbbr` 按模型名里的版本号生成缩写（glm-5.4→GLM5.4，Flash 不变）；压缩小标签行改为等比收紧，避免标签变长后把最右侧标签挤出可视区。验证：语法与标签回归通过，线上页面已生效，内置浏览器三个视口实测无标签被挤出、无文字被切，`owner-check` 结论「可直接交付」。还原：改前备份 `workspace-jiweixia/tmp/token_dashboard.html.bak.20261124_glm_abbr`，或去掉 `templates/token_dashboard.html` 里的两处改动。详见[变更说明](变更说明_20261124_模型缩写带版本号.md)。

补入额度布局的原始取舍和撤回记录。详见[11 月 23 日变更及验证](变更说明_20261123_额度板块布局调整.md)。

### 2026-09-11 (#12) — 系统性维修：R1/R2 确认bug + Y1-Y11 风险处置 + B1-B7 优化（基围虾 / CEO方案亲撰·匡书记拍板）

**背景**：0911 只读审查实测实锤两处确认 bug 同根因——OpenClaw 8.2 升级删掉 `sessions` 表后，
server.py 两处 sqlite 查询必抛 no such table 且被裸 except 静默吞掉：R1 使 issue-0183 的
sqlite 真源覆盖自 8.2 起完全失效（issue-0295 9-7 复发直接根因）；R2 使定时任务总览模型列
自 8.2 起恒显配置值。方案：`tickets/0911-看板系统性维修/01_方案.md`（CEO 亲撰，L0 通过 0红3黄）。

**变更内容**（`token_dashboard_server.py` + `templates/token_dashboard.html`）：

1. **R1**：`_refresh_updated_at_from_sqlite` 换 `session_windows` 表，字段选
   `COALESCE(transcript_updated_at, updated_at)`（transcript 写入时间与 0183 语义完全对口，
   实测运行中 age<1s）；吞错改 warning（per-agent 限流 5min）
2. **R2+B1**：`_cron_job_recent_model` 换 `session_windows` 表，直接取自带 `model` 列
   （实测真值），model 为空才回退 transcript_events；失败打日志
3. **Y1** WS 重连 sync 补 ok 检查（失败响应不再清空活动状态）
4. **Y3** `_agent_active_runs` 改 sessionKey 维度（并发会话不再互相清标记），消费端聚合回 agentId
5. **Y4** transcript 读失败/旧 jsonl 回退：补日志 + stale 标志透传前端「⏳旧」角标
6. **Y5** sessions 缓存回退旧数据时响应带 `_stale`/`_staleAgeSec`，界面显示「数据滞后」角标
7. **Y6** WS token 每次重连重读（轮换后不再永久失联）；无 token 不再 abort 线程
8. **Y7** 新增 `_is_gateway_cmd()` 词级统一口径，修复 PID 子串误配
9. **Y8** 快照写入补 `updatedAt`（修裁剪排序定时炸弹）
10. **Y9** 内存看门狗改 ps 当前 RSS（弃 ru_maxrss 历史峰值语义）
11. **Y11** 前端 4 处插值补 `mEsc` 转义；**Y10** 0.0.0.0 暴露按方案明示不修仅记录
12. **B2-B7**：ps 快照加 rss 列三处复用；cron 查询加 @cached(120)；额度轮询文案修正；
    模型分布缓存 key 降维（集合hash）；WS 错误限流按类型分桶；sqlite3 提模块级

**验证**（02_验证记录.md 全量落盘）：金丝雀全过——kickstart 重启后 18888 即时恢复；
模型列 11/41 job 显真值（含配置≠实际对照样例）；本任务运行中 age=22s 持续跟进=R1 生效实锤；
看门狗无异常；Y2 实测成立记录关闭（sessions.list 不含 subagent hasActiveRun，sqlite 兜底链已验证复活）。

**次日 04:00 网关重启窗口**：观察 Y1 修复效果（reconnect sync 日志），CEO 跟到底。

### 2026-08-15 (#11) — 修复 subagent updatedAt 冻结导致看板误判「不在工作」（issue-0183）（基围虾 / 匡书记指令）

**背景**：2026-08-15 12:08 CEO spawn 基围虾两个并行任务，任务真实执行中（sqlite transcript
12:10-12:31 每分钟持续写入），但 12:18 匡书记查 token 看板发现基围虾（CTO）显示不在工作——
监控数据失真（issue-0183，P2）。排查实锤：CLI 数据源 `openclaw sessions --json` 对运行中
subagent session 的 updatedAt 冻结在 spawn 观察时刻（16 分钟不刷新），叠加 Gateway 对
subagent run 不发 WS 活跃事件（双通道同时对 subagent 失明）→ effective_age 超 90 秒阈值
→ 误判 waiting「不在工作」。

**变更内容**（仅 `token_dashboard_server.py`，2 处）：

1. 新增 `_refresh_updated_at_from_sqlite()`：读各 agent 的
   `~/.openclaw/agents/<agentId>/agent/openclaw-agent.sqlite` 的 `sessions.updated_at`
   （真实写入时间，运行中实测 age<1s），按 session_key 精确对应后取 max 覆盖 CLI 滞后
   updatedAt。会话彻底结束后 sqlite updated_at 停止前进，不影响 idle/stale 判定
2. `_get_cached_sessions()`：在 `merge_with_snapshot()` 之后调用上述函数（sqlite 真源覆盖），
   且 ageMs 改为在 sqlite 覆盖后重算（R1 修复：否则前端直接消费的 s.ageMs 仍是 CLI 滞后值）

**已知债务**：R2-1（对焦虾第2轮）——sqlite 查询为全表扫无 LIMIT/索引；sessions 为本地小表
（仅元数据行，千行级），全表扫开销可忽略；若量级增长需加 LIMIT/索引（代码内注释已标注）。

**不改动**：
- 状态判定逻辑本身（WS TTL 90秒 / updatedAt working 阈值 90秒 / idle 600秒）不变
- subagent 归属聚合逻辑不变（一直存在且正常，subagentCount 实时准确）
- 前端 `token_dashboard.html`、`merge_with_snapshot()` 快照逻辑、WS 监听均不动

**恢复方法**：删除 `_refresh_updated_at_from_sqlite()` 函数及 `_get_cached_sessions()` 中的
调用行（ageMs 重算段一并回退）即可回到修复前行为。

**验证**：端到端复现实测（2026-08-15 13:24）——修复前父 session yield 挂起时子 session
ageMs=167829ms（判 waiting，完全复现事故场景）；修复后 spawn 测试子 session + 父 session
挂起，子 session 两次采样（间隔 25 秒）看板均显示 working、ageMs<3 秒。✅ 通过

### 2026-08-14 (#10) — 隐藏 zai（智谱海外）卡片，停止其额度查询（基围虾 / 匡书记指令）

**背景**：智谱海外 Coding Plan 于 2026-08-07 到期未续费。2026-08-14 基围虾用
`openclaw onboard --auth-choice zai-coding-cn` 重写 openclaw.json 的 zai provider，
实际挂国内端点 open.bigmodel.cn + 国内 Key，与 zhipu 完全同 Key 同端点同额度接口。
看板 `_get_providers()` 动态读 openclaw.json → “智谱 BigModel（海外）”卡片重新出现，
且每次轮询多打一次与 zhipu 卡完全重复的额度 API（数据一模一样，纯浪费带宽）。

**匡书记指令（2026-08-14 21:11）**：方案A改良版——代码留着以防万一，
但看板不展示该卡片、不为其消耗内存/带宽。

**变更内容**（仅 `token_dashboard_server.py`）：

1. 新增模块级 `HIDDEN_PROVIDERS = {'zai'}`（带注释说明原因和恢复方法）
2. `_get_providers()` 循环开头跳过隐藏 provider → zai 不进 /providers 响应 →
   前端无卡片；`/quota/zai` 找不到 provider 返 404 → 服务端不再为其发起任何额度查询/缓存

**不改动**：
- openclaw.json 的 zai provider（全厂 default 模型 zai/glm-5.2 的路由依赖，绝不能删）
- `PROVIDER_QUOTA_API` 的 `'api.z.ai'` 条目、`PROVIDER_LABELS` 的 `'zai'` 条目均保留（以防万一）
- zhipu（智谱国内）卡片不受影响

**恢复方法**：从 `HIDDEN_PROVIDERS` 集合中移除 `'zai'` 即可。

**备注**：config.json 的 `zhipu.overseas_key`（8b7e...开头）已无任何代码引用，
保留不动 —— 2026-08-07 已到期未续费，死配置。

### 2026-07-22 (#9) — Session认证改用JWT无状态Token（海螺 / 匡书记指令）

**背景**：Token看板登录session存在内存字典 `_sessions = {}` 里，每次看板重启session全丢，用户被迫重新登录。改用JWT（无状态token），token自带签名+过期时间，服务器不需要存储任何session状态，重启不丢失登录。

**变更内容**：

1. **新增JWT工具函数**（`token_dashboard_server.py`）
   - `_get_jwt_secret()` — 延迟初始化JWT密钥，基于认证密码派生
   - `_b64url_encode()` / `_b64url_decode()` — Base64 URL安全编码
   - `_jwt_create(user, expires_in)` — 生成JWT token（header.payload.signature）
   - `_jwt_verify(token)` — 验证签名+过期时间，使用 `hmac.compare_digest` 防时序攻击
   - 新增 imports：`hmac, hashlib, base64`

2. **替换session相关函数**
   - `_create_session()` → 调用 `_jwt_create()`，不再生成随机token存字典
   - `_check_session()` → 从Cookie读JWT并用 `_jwt_verify()` 验证，不再查字典

3. **删除不再需要的代码**
   - 删除 `_sessions = {}` 内存字典
   - 删除 `_SESSION_FILE` 持久化路径
   - 删除 `_save_sessions()` / `_load_sessions()` / `_cleanup_expired_sessions()`
   - 删除 `_load_sessions()` 启动调用
   - 删除 do_POST /login 中的 `_cleanup_expired_sessions()` 调用
   - 简化 /logout 路径：不再遍历Cookie删session，只让浏览器删Cookie

4. **不改动**
   - Cookie设置逻辑（Max-Age/SameSite/remember等）不变
   - 前端不动
   - 认证流程不变（_require_auth / _send_auth_challenge 等）
   - 本地免认证逻辑不变

**验证结果**：
   - ✅ 语法检查通过
   - ✅ 看板启动正常，页面可访问
   - ✅ 登录生成JWT token（格式：header.payload.signature）
   - ✅ **重启看板后同一个Cookie仍然有效**（核心目标达成）

### 2026-07-15 (#8) — 更新Token看板定时任务/运行服务展示信息（基围虾 / 匡书记指令）

**背景**：匡书记要求检查并更新Token看板上的定时任务/运行服务记录，确保信息准确反映最新配置。

**变更内容**：

1. **心跳配置展示修复**（`token_dashboard_server.py`）
   - `_get_heartbeats()` 原逻辑：跳过 `every=0m` 的 agent，导致关闭心跳的虾（如罗氏虾）不在看板显示
   - **修复**：改为返回**全部 agent 的心跳状态**，`every=0m/0` 的显示为「已关闭」+ `enabled=false`
   - 效果：看板现在清晰展示所有12只虾的心跳状态，罗氏虾显示「○ 关闭」，基围虾显示「360m ● 启用」

2. **Cloudflare Tunnel 用途描述更新**（`token_dashboard_server.py`）
   - `LAUNCH_PURPOSE['com.openclaw.cloudflared']` 原描述：「量化看板 · Cloudflare Tunnel 外网穿透」
   - **更新**：「运维 · Cloudflare Tunnel 外网穿透（token-dashboard.crypto-signal.work / quant-dashboard）」
   - 原因：该 tunnel 同时服务于 token-dashboard 公网域名和量化看板，描述需准确

3. **Cron总览页面新增心跳配置板块**（`cron.html`）
   - 原 `/cron` 页面只有 OpenClaw Cron / 系统 Crontab / LaunchAgent 三个板块
   - **新增**：第四个「💓 心跳配置」板块，展示所有虾的心跳周期、投递目标、启停状态
   - 与主看板（`token_dashboard.html`）的心跳表格数据同源，保持一致

**验证结果**：
- ✅ 主看板 `/`：心跳表格显示12只虾，罗氏虾「已关闭 ○ 关闭」、基围虾「360m telegram ● 启用」
- ✅ `/cron` 页面：新增心跳板块，数据与主看板一致
- ✅ LaunchAgent 列表：`com.openclaw.cloudflared` 描述更新为含 token-dashboard 域名
- ✅ `/cron-json` API：返回全部12条 heartbeat 记录（含已关闭的）

**服务重启**：`launchctl unload/load com.openclaw.token-dashboard`，服务正常启动（PID 54896）

**执行人**：基围虾（CTO）

---

### 2026-07-15 (#7) — Token看板公网部署 + HTTP Basic Auth密码保护（基围虾 / 匡书记指令）

**背景**：Token看板原先仅本地访问（localhost:18888），匡书记要求随时随地查看虾厂运行状态。

**部署内容**：
- 🌐 **公网域名**：`https://token-dashboard.crypto-signal.work`
- 🔒 **HTTP Basic Auth**：用户名 `kuangsiyu`，密码从量化看板 `.env` 读取（`DASHBOARD_PASSWORD`），不硬编码
- 🛡️ **密码保护范围**：全部路径（/、/providers、/agent-status、/cron-json、/health-json、静态文件等）
- 🔄 **Cloudflare Tunnel**：复用现有 `quant-dashboard` tunnel，新增 ingress 规则 `token-dashboard.crypto-signal.work → http://localhost:18888`
- 📋 **DNS记录**：通过 Cloudflare API 添加 CNAME → `4ebc3299-4133-4f10-89a1-b08f862cc683.cfargotunnel.com`

**技术实现**：
- `token_dashboard_server.py`：
  - 导入 `base64` 模块
  - 新增 `_AUTH_ENV_PATH`、`_BASIC_AUTH_USER`、`_BASIC_AUTH_PASS`
  - 新增 `_load_auth_password()`：从量化看板 `.env` 读取 `DASHBOARD_PASSWORD`
  - 新增 `_check_basic_auth()`：解析 Authorization header，验证用户名密码
  - 新增 `_send_auth_challenge()`：返回 401 + `WWW-Authenticate: Basic realm="Token Dashboard"`
  - 新增 `_require_auth()`：统一认证检查，未通过返回 401
    - **本地访问白名单**：直接访问 `127.0.0.1`/`localhost`（无 `CF-Connecting-IP` 头）免认证，方便调试
    - **Cloudflare Tunnel 请求**：带 `CF-Connecting-IP` 头，需要认证
  - `do_GET()` 入口：所有请求先过 `_require_auth()`，未认证直接返回 401
  - 静态文件分支（`super().do_GET()`）：同样先过认证

**验证结果**：
- ✅ `curl http://127.0.0.1:18888/` → 200（本地免认证）
- ✅ `curl -u kuangsiyu:shrimp2026 https://token-dashboard.crypto-signal.work/` → 200
- ✅ 浏览器访问 → 弹出密码框，输入后正常显示看板
- ✅ `curl https://token-dashboard.crypto-signal.work/`（无密码）→ 401
- ✅ `/providers`、`/agent-status` 等 API 端点同样受保护

**运维备注**：
- 密码变更：修改量化看板 `.env` 的 `DASHBOARD_PASSWORD`，重启 `token-dashboard` 服务生效
- 回滚：删除 `~/.cloudflared/config.yml` 中 `token-dashboard` ingress 规则 + DNS记录，重启 cloudflared
- 本地访问仍可用：`http://localhost:18888`（无认证，方便调试）

**执行人**：基围虾（CTO）

---

### 2026-06-29 (#6) — 加入 Kimi（Moonshot）Coding Plan 额度支持（匡书记指令）

**背景**：Kimi 当前在用（`kimi/kimi-for-coding`），但 Token 看板不显示其额度。

**踩坑（2026-06-29 当日发现）**：
- Kimi 有两套完全独立的 Key 体系：**Coding Plan Key**（`sk-kimi-...`，72字符，用于 Coding/对话）和 **Open Platform Key**（`sk-...`，48字符，用于普通API按量付费），**不可混用**
- 普通余额端点 `api.moonshot.cn/v1/users/me/balance` 对 Coding Plan 用户永远返回0，必须用 Coding Plan 专用额度端点 `api.kimi.com/coding/v1/usages`
- **必须带 User-Agent: `KimiCLI/1.6`**，否则 401
- 端点返回：周额度（7天滚动）+ 5分钟频限 + 并行限制

**后端 token_dashboard_server.py：**
- `PROVIDER_QUOTA_API` 新增 `api.kimi.com` → `kimi_coding_plan` 映射
- `PROVIDER_LABELS` 新增 `kimi: 'Kimi（Moonshot）'`
- `_get_providers()`：kimi provider 优先匹配 Coding Plan 额度 API（baseUrl 与额度端点 host 不同，走 pid 硬匹配）
- `_proxy_quota()`：kimi.com 加入代理列表；新增 User-Agent 注入逻辑（`KimiCLI/1.6`）

**前端 token_dashboard.html：**
- CSS `.provider-tag-kimi` 粉色样式
- `PROVIDER_TAG_MAP` 新增 `kimi`
- `MODEL_COLORS` 新增 kimi/moonshot 粉色配色
- `modelAbbr()` 返回 `'Kimi'`
- `fetchProviderQuotas()` 新增 `kimi_coding_plan` 分支：渲染周额度进度条 + 5分钟频限 + 下次重置时间

**文档**：README.md 新增「Provider 踩坑记录」章节，记录 Kimi 两套 Key 体系差异及额度查询注意事项。

**审核**：对焦虾四维审查通过（0 红色阻断，3 项 🟡 建议非阻塞）。

---

### 2026-06-25 (#5) — 模型分布区重构 + 海外区分 + subagent 合并（基围虾 / 匡书记指令）

本轮匡书记实时迭代，分 4 次送审（v1-v4 全部对焦虾交叉审核通过，0 红色阻断）。

**前端 token_dashboard.html：**
- 🐛 **空数据兜底**（v1）：`renderModelArea` 无近期调用时不再 `return null`（整块消失），改渲染灰色「暂无调用」占位 chip + 灰条，保持所有卡片视觉一致
- 🎨 **卡片对齐**（v2）：固定 `.ac-model` 34px + `.ac-model-chips` 单行（nowrap+overflow hidden）消除 chip 数量导致的高度跳变；`!s`（无 session）分支去「状态」行 + 补上下文条，与 `s` 分支结构对齐 → 全部卡片模型条/上下文条横向对齐（DOM 实测 mbarTop 全 76、ctxTop 全 131）
- 🔄 **模型区重写**（v3）：最新调用的模型排最左（不再按次数）+ 最左 chip 加循环光扫（标识“当前在跑”）；模型≥3 时压缩成「色点+首字母」(DS/GLM/QW…，hover 看全名)；删除时间戳（最左即最新，信息冗余）→ 顺带解决多 chip 挤压
- 🌐 **海外/国内区分**（v4）：
  - 额度卡片：海外智谱（name 含“海外”）加蓝色左边框 + 蓝标题 + 🌐 徽章
  - 模型 chip：provider==='zai'（海外端点）的 chip 加 🌐（如“glm-5.2×10 🌐”）
  - 空兜底：modelProvider==='zai' 也标 🌐
- 🧹 清理 dead code：`relTimeShort` 函数 + `.ac-model-time` CSS

**服务端 token_dashboard_server.py（v4）：**
- 🔗 **subagent 模型合并**：`_recent_model_dist` 现合并主 session + 所有 subagent session 的 transcript，按时间统一排序后取最近 N 条统计 → agent 的模型 chip 区包含分身的模型调用（“谁在干活、用什么模型”，GLM/DS 限流时一眼看到分身切了什么模型）
  - 抽取 `_read_session_transcript` 供主/子复用；`agent_info` 收集 `subagentSessionIds`；调用点 `sorted(set(...))` 去重防双倍计数
  - cache_key 加 `|subs:` 后缀区分主-only 与合并路径
- `_last_actual_model` 现为零调用 dead code（向后兼容保留）

**审核**：v1/v2/v3/v4 共 4 轮对焦虾交叉审核全部 ✅ 通过（0 红色阻断），dead code/typo/去重等 advisory 已采纳。

**运维**：diff 命令退出码 1（文件有差异）被 exec 误显 ⚠，以后 diff 加 `|| true` 规避（非 bug）。

### 2026-06-24 (#4) — html 覆盖事故修复 + 源码去分叉（基围虾 / 匡书记指令）

- 🐛 **html 改动覆盖事故**：罗氏虾改「模型分布」功能时基于旧版 html，覆盖了基围虾 19:26 加的 minimax 前端改动（MiniMax卡片/nav/百炼卡片全丢）。根因：多 agent 改同一 html + 物理双份分叉。
- 🔧 **合并修复**：以罗氏虾模型分布版为基底，重新合入 minimax_quota + no_quota(百炼) + nav 三处，适配罗氏虾重构后的 renderQuotaCard(name,subtitle,limits,level) 4参签名。四块功能共存无破坏，JS node --check 通过。
- 🧹 **源码去分叉**：删 3 个僵尸副本（scripts/server.py、projects/html、projects/push）+ 6 个 .bak，每文件物理唯一。拓扑：server.py@projects(git管理,plist跑)、html+push@scripts(DIR/cron指)。
- ⚠️ **中途事故**：python open(w) 无 encoding 把 html 写空过一次（surrogate崩溃+'w'截断），从备份恢复干净。教训已记 MEMORY.md。
- ✅ **对焦虾审核通过**（临时审核 v1，三块全核实属实无破坏）。
- 📋 遗留 advisory（后续处理）：①renderQuotaCard 的 level 死参数可移除 ②no_quota 文案硬编码「阿里云控制台」③README systemd 部署示例漂移（应改 launchctl/openclaw cron）。
- 🐞 暴露 review_tracker 计数 bug：技术故障(限流)被算进内容不通过轮次，致 self_check 误判，待修。

### 2026-06-23 (#2) — MiniMax 接入 + 模型显示修复（基围虾 / 匡书记指令）

- 🆕 **新增 MiniMax（编程套餐）额度监测**（看板 + TG推送）
  - 端点：`GET https://api.minimaxi.com/v1/token_plan/remains`，Bearer key，**走代理**（实测直连频繁超时，`_proxy_quota` 条件需含 `'minimaxi' in api_url`）
  - 返回 `model_remains[]`：`model_name=general`(文本/代码,关注这个) / `video`(视频,不用)
  - 字段：`current_interval_remaining_percent`(5h窗口剩余%) / `current_weekly_remaining_percent`(周剩余%) / `end_time`/`weekly_end_time`(ms,=nextReset)
  - ⚠️ **方向坑**：MiniMax 给「剩余%」，智谱给「已用%」→ 集成时 `已用%=100-剩余%`
  - 5h窗口=18000000ms 正好匹配 `PERIOD_MS[3]`，周=604800000ms 匹配 `PERIOD_MS[6]`，可直接复用 `renderQuotaCard`/颜色/倒计时逻辑
  - 改动：server `PROVIDER_QUOTA_API`+`PROVIDER_LABELS` 加 minimax；html `fetchProviderQuotas` 加 `minimax_quota` 分支；push 同步加 minimax 分支

- 🐛 **修复 /agent-status 模型显示不准 + 无 provider 标签 + 跳变**
  - **根因1**：原 `agent_info[aid]['model']=s.get('model')` 取的是 session **配置/默认模型**，不是实际调用模型（例：实际用 MiniMax-M3 但显示成默认 ds-pro），且未返回 `modelProvider`，前端 `providerTag(s.modelProvider)` 永远为空
  - **根因2**：原取「updatedAt 最大的 session」含 subagent/心跳/slash，模型随后台任务跳变
  - **修复**：移植推送脚本的 `_last_actual_model()` 从 transcript jsonl 读最后一条 assistant 的真实 model/provider（带30s缓存）；模型来源限定 **direct 主会话**（排除 subagent/heartbeat/slash/main），返回 `modelProvider` 供前端渲染 tag（含 minimax tag，前端 CSS/JS 已就绪）
  - **遗留语义**：一个 agent 常有多个 direct 会话（TG/微信/跨虾）跑不同模型，「最新主会话」仍会随实时活动切换；如需固定某一语义（如仅 owner TG 主线 / 默认模型 / 模型集合）待匡书记定

- 🔴 **关键运维坑（上次崩溃根因，务必记牢）**
  - **看板有两份源码且已分叉**：
    - 运行的后端 = `projects/token-dashboard/token_dashboard_server.py`（plist `WorkingDirectory` 指此，相对路径启动）— git 权威源码
    - `scripts/token_dashboard_server.py` 是部署副本，**不在跑**
    - 运行的前端 = `scripts/token_dashboard.html`（server 里 `DIR` 硬编码 `scripts/`）
    - push 实际跑的是 `scripts/token_usage_push.py`（openclaw cron `[jiweixia] Token用量推送` 触发），projects 那份不在跑
    - ⚠️ 改文件前先确认「谁在跑」：后端改 projects/，前端/推送改 scripts/。否则改了不生效（上次凌晨即栽在此，改了 scripts/ 但跑的是 projects/）
  - **服务由 launchctl 管**（不是 systemd！旧 SOP 写错）：label `com.openclaw.token-dashboard`，重启 `launchctl kickstart -k gui/$(id -u)/com.openclaw.token-dashboard`
  - plist 无 HTTP_PROXY 环境变量 → server 内需在 `_proxy_quota` 显式判断走代理的外语域名：`z.ai`/`deepseek`/`minimaxi` 走 `_PROXY_OPENER`，`bigmodel`（国内CDN稳定）走直连 `urlopen`
  - 顺手修复：重启时清掉了一个卡死跑满 99.6% CPU 的旧看板进程
  - 执行人：基围虾（CTO）

### 2026-06-23
- 🐛 **修复 subagent 模型思考期间被误判为"等待中"**
  - **根因**：模型思考（thinking）期间30-90秒不产生 WS 事件也不更新 updatedAt，
    原 WS TTL=10秒、updatedAt 阈值=20秒，思考中的 agent 被误判为"等待中"
  - **典型场景**：扇贝 spawn 的 subagent 在模型思考时，看板显示"等待中"而非"工作中"
  - **修复**：WS TTL 10秒→90秒，updatedAt working 阈值 20秒→90秒
  - **效果**：覆盖 GLM-5.2 thinking 模式的完整窗口（30-90秒），思考期间持续显示"工作中"
  - **代价**：agent 停止后最长 90秒+15秒轮询=105秒才显示"等待中"（可接受）
  - 执行人：基围虾（subagent）

### 2026-06-20 (#3)
- 🐛 **第五轮：事件监听循环仍不工作，决定整体重写**
  - 根因1：subscribe响应被插队health事件吃掉（已修）
  - 根因2：`except Exception: break` 静默退出（已修：改continue）
  - 根因3（未解决）：subscribe ok=True后事件监听循环仍0事件。CEO独立测试6个事件正常，看板代码0个。怀疑代码结构/缩进问题
  - 决策：停止修补，基围虾用CEO验证过的脚本逻辑整体重写 `_ws_listener_loop()`

### 2026-06-20
- 🔧 优化agent停止检测延迟：WS TTL 30s→10s，updatedAt working阈值 60s→20s
  - 改前：agent停止后最长61秒才检测到
  - 改后：agent停止后最长35秒检测到（20s降waiting + 15s前端轮询）
  - idle阈值600s不变
  - 执行人：基围虾（subagent）

### 2026-06-18
- 新增海马（haima）— CFO（财税+法务+预算），模型 zhipu/glm-5.2，fallback deepseek/deepseek-v4-pro，Bot @ksiyu_011_bot
- 扇贝（shanbei）职责调整 — 原CFO → 现纯量化/股票/虚拟货币
- 执行人：CEO罗氏虾（通过sessions_spawn）

### 2026-06-18 (#2)
- 🆕 海星项目新增2条Cron：
  - **AI影视数据采集**：每日 05:00，agent haixing（海星），model zhipu/glm-5.2，fallback deepseek/deepseek-v4-flash，delivery via @haixing_bot
  - **网站健康检查**：每3小时，agent haixing（海星），model zhipu/glm-5.2，fallback deepseek/deepseek-v4-flash，delivery via @haixing_bot
- 修复：网站健康检查 cron agentId 从 main 改为 haixing（统一归属海星项目）
- 来源：CTO基围虾（匡书记批准）

### 2026-06-20 (#1)
- 🐛 **修复 WS 监听死功能**（重大修复）
  - **根因1**：`connect` RPC 使用 `minProtocol: 4`，但 Gateway 要求 `minProtocol: 3` 才能通过验证。原代码 connect 返回 `ok: false` 后仍继续执行，导致 WS 实际未认证成功
  - **根因2**：connect 成功后未调用 subscribe（当时用的 `chat.subscribe` 方法名有误，见 #2 修复）
  - **根因3**：connect 响应未检查 `ok` 字段，只检查了 `type == 'res'`
  - **修复**：①`minProtocol` 改为 3 ②connect 后追加 subscribe 调用 ③配置 `logging.basicConfig` 使 WS 调试日志可见
  - 验证：重启后 `wsConnected: True`，日志可见 subscribe 响应，事件流正常接收（agent/health/presence 事件）
  - 执行人：基围虾（subagent）

### 2026-06-20 (#2)
- 🐛 **修复 WS 监听方法名错误 + scope缺失**（CEO实测发现）
  - **根因1**：上次修复用的 `chat.subscribe` 方法 Gateway 根本不支持（返回 `unknown method: chat.subscribe`），正确方法是 **`sessions.subscribe`**
  - **根因2**：scopes 缺少 `operator.admin`，导致权限不足
  - **修复**：①`chat.subscribe` → `sessions.subscribe` ②scopes 追加 `operator.admin` ③新增 `session.message` 和 `sessions.changed` 事件监听（subscribe 后实际推送的事件类型）
  - 验证：15秒内收到9个非health事件（session.tool/session.message/agent），涵盖 jiweixia 和 pipixia
  - 执行人：基围虾（subagent）

### 2026-06-23 (#3) — 看板 Crash 修复 + 安全审计整改（基围虾 / 匡书记指令）

- 🐛 **修复看板内存泄漏（RSS 2GB → 34MB）**
  - 根因1：`_model_cache` 无界增长（session_id=UUID 永不重复），每次 Gateway 重启新增一批 → 加 `_MODEL_CACHE_MAX=256` + LRU 淘汰
  - 根因2：`save_snapshot` 无裁剪 → 加 `_SNAPSHOT_MAX_KEYS=500`
  - 根因3（4h后引入的新 bug!）：`_trim_snapshot_data` 函数定义丢失 → 补回
  - plist 加软件 RSS 512MB / 硬件 RSS 1GB；/dev/null → 日志文件

- 🔴 **修复 WS 死循环内存泄漏（50 分钟 RSS 2GB，看板反复崩溃的终极根因）**
  - 代码：事件监听循环 `except Exception: _log_ws_error(e); continue  # 不能 break，要 continue`
  - 机制：Gateway 重启 → WS 断开 → `ws.recv()` 抛异常 → `continue` 回到已死的 socket → 立即再抛 → 死循环，每秒数千次异常对象堆积
  - 修复：`continue` → `break`，让外层 10s 重连循环接管
  - 教训：LLM 过度防御注释「不能 break」是反直觉的陷阱——`continue` 不是不退出，是退回去再跑一遍，连接死后就是永动机
  - 代码来源：2026-06-20 WS 监听器重写时加入，始终未 commit git（Not Committed Yet），作者不可追溯（推测 subagent 生成）

- 🆕 **新增百炼 DashScope 占位卡片**（社区实锤无余额 API，no_quota 类型）

- 🔴 **P0 Bot Token 明文清理**（对焦虾审计）
  - 6 处明文改为从 `.bot_token_jiweixia`（600）读；api-keys_SOP.md.bak trash

- 🐛 **P1 修复**：死代码标记、Direct heartbeat 对齐、cron 重复删除、定时启停

- 🎨 主页加 `📋 定时任务总览` 导航链接 → /cron 页面

- 📝 执行人：基围虾  / 审计人：对焦虾（v4）

## 2026-06-27 邮件监听模块新增

- **新增文件**：`email_monitor.py` — 每30分钟检查Claw邮箱未读邮件
- **功能**：检测到新邮件时，通过CTO Bot推送给匡书记TG私聊 + token看板显示邮件状态
- **去重**：首次运行初始化基线（不推历史邮件），后续只推真正新到的
- **看板**：新增 `/email-status` API端点 + HTML看板「📬 邮箱监控」卡片（每2分钟刷新）
- **Cron**：`*/30 * * * * python3 email_monitor.py`
- **执行人**：基围虾（CTO）
- **原因**：匡书记要求邮件提醒融合到token-dashboard项目（不是量化信息看板）

### 2026-07-22 (#9) — 修复单线程假死：HTTPServer→ThreadingHTTPServer + quota超时防御（海螺）

**背景**：Token看板使用 `http.server.HTTPServer` 单线程模型，上游API慢响应时阻塞所有请求导致502。

**改动内容**：
1. **HTTPServer → ThreadingHTTPServer**（第1647行）：每个HTTP请求在独立线程处理，上游慢响应不再阻塞其他请求。ThreadingHTTPServer 是 Python 3.7+ 标准库，无需额外依赖。
2. **_proxy_quota timeout 10→5秒**（第1298/1301行）：缩短上游API等待时间。
3. **新增504超时处理**（第1308-1314行）：`urllib.error.URLError` 和 `TimeoutError` 单独捕获，返回 HTTP 504 + `{"error":"上游API超时","cached":false}`，不触发通用502异常路径。

**不改动**：前端轮询、WebSocket监听线程、memory_watchdog、其他路由。

**执行人**：海螺（后端开发）
**原因**：单线程模型导致上游慢响应时整个看板假死502

### 2026-07-22 (#9) — 后端性能优化7项升级（海螺 / 匡书记指令）

**背景**：Token看板经CEO通读+CTO评审，确定7项P0+P1改动，提升性能与安全性。

**变更内容**：

1. **新增@cached通用缓存装饰器**（P0）
   - 新增 `import functools`，新增 `cached(ttl_seconds)` 线程安全缓存装饰器
   - 减少重复subprocess调用

2. **5个数据源函数加缓存**（P0）
   - `_get_system_health()` → `@cached(30)`
   - `_get_openclaw_cron()` → `@cached(60)`
   - `_get_crontab()` → `@cached(60)`
   - `_get_heartbeats()` → `@cached(60)`
   - `_get_launch_agents()` → `@cached(60)`

3. **SQLite查询加LIMIT 30**（P0+）
   - transcript_events查询从全量→ `ORDER BY seq DESC LIMIT 30` + 反转恢复正序
   - 防止超长session拖慢看板

4. **Quota API缓存+超时fallback**（P0）
   - 新增 `_quota_cache` 模块级缓存（60s TTL）
   - 超时/错误时fallback到上次成功缓存（标记`cached:true`），无缓存才返回504
   - 不再裸504

5. **CORS收紧**（P1安全）
   - 新增 `_ALLOWED_ORIGINS` 白名单 + `_cors_origin()` 辅助函数
   - 所有 `*` → 动态判断，只允许 `127.0.0.1:18888` 和 Cloudflare Tunnel域名

6. **AGENT_NAMES去重**（P1）
   - 删除 `_get_heartbeats()` 内部重复定义的 `AGENT_NAMES` dict，统一用全局定义

7. **plistlib替代PlistBuddy**（P1）
   - `_get_launch_agents()` 改用 `plistlib.load()` 一次性读plist
   - 从15个plist × 4次subprocess = 60次 → 0次subprocess

**影响范围**：仅Token看板自身，不影响Gateway/其他虾/外部服务

---

## 2026-07-22 Session持久化（方案A）— 海螺

**问题**：登录session只存内存字典 `_sessions`，看板每次重启session全丢，用户Cookie还在但服务器找不到token，被迫重新登录。

**改动**（仅 `token_dashboard_server.py`）：
1. 新增 `_SESSION_FILE` 常量 → `data/sessions.json`
2. 新增 `_save_sessions()`：内存session同步写磁盘JSON（带锁，异常只warning不炸）
3. 新增 `_load_sessions()`：启动时从磁盘加载，自动过滤过期session
4. 启动流程：`_load_auth_password()` 后调用 `_load_sessions()`
5. 写盘时机：`_create_session()` / `_check_session()`删过期 / `_cleanup_expired_sessions()` / `/logout` 共4处

**不改**：Cookie设置逻辑（Max-Age/SameSite）、认证流程、前端。

**验证**：
- `py_compile` 通过；grep确认7处改动全部落位
- 登录 → `data/sessions.json` 生成 ✓
- kill进程 → launchd自动重启 → 旧Cookie访问仍200（连续两轮验证）✓
- 注意：`_load_sessions()` 的INFO日志在 `logging.basicConfig` 之前执行，被默认WARNING阈值吞掉，日志里看不到「从磁盘加载了N个session」属正常现象，功能不受影响

**影响范围**：仅Token看板自身，不影响Gateway/其他虾/外部服务

---

## 2026-07-22 更正：方案A已被JWT无状态方案取代 — 海螺

**情况**：海螺在执行方案A（JSON文件持久化）过程中，发现 `token_dashboard_server.py` 于22:06被替换为 **JWT无状态认证方案**（HS256签名，密钥从DASHBOARD_PASSWORD派生，服务端零存储）。方案A的改动（_SESSION_FILE/_save_sessions/_load_sessions）已不在当前代码中。

**JWT方案验证结果**（海螺实测）：
- `py_compile` 通过
- 本地127.0.0.1免认证（设计如此，`CF-Connecting-IP`头模拟Tunnel流量才可测认证链）
- 模拟Tunnel无cookie → 302跳登录 ✓
- 模拟Tunnel带JWT cookie → 200 ✓
- kill进程（PID 17481）→ launchd自动重启（PID 18725）→ 同一JWT仍200 ✓（重启不丢登录态，问题已解决）

**遗留**：
- `data/sessions.json` 是方案A测试的残留文件，JWT方案下已无用，可删
- 方案A的审查任务（对焦虾）基于旧代码，结论不适用当前JWT版本，JWT版本建议重新送审

### 2026-07-23 (#10) — MiniMax 编程套餐到期下线（基围虾 / 匡书记指令）

**背景**：MiniMax 编程套餐即将到期不续费，需要从看板上去掉，后端不抓数据。代码注释保留备用。

**变更内容**：

1. **后端 `token_dashboard_server.py`**
   - `PROVIDER_QUOTA_API` 字典：注释掉 `'api.minimaxi.com'` 行
   - `PROVIDER_LABELS` 字典：注释掉 `'minimax'` 行
   - `_proxy_quota` 代理判断：去掉 `'minimaxi' in api_url` 条件（注释说明）

2. **前端 `token_dashboard.html`**
   - CSS：注释掉 `.provider-tag-minimax` 样式
   - `PROVIDER_LABELS`（PROVIDER_TAGS）：注释掉 `minimax` 条目
   - `MODEL_COLORS`：注释掉 `minimax` 颜色映射
   - `modelAbbr()`：注释掉 `if (m.includes('minimax'))` 分支
   - `fetchProviderQuotas()`：注释掉 `else if (p.quotaType === 'minimax_quota')` 整个渲染分支

3. **备注**：所有代码注释保留，未删除，如需恢复取消注释即可

**决策来源**：匡书记指令

**执行人**：基围虾（CTO）

## 2026-09-03 安全加固三连（issue-0235 对焦虾第1轮历史欠账清偿）— 基围虾

**改动**（token_dashboard_server.py）：
1. **R1 密码比较常量时间化**：do_POST 登录校验 `==` 改 `hmac.compare_digest`（用户名+密码双字段），防时序侧信道
2. **R2 JWT 密钥 PBKDF2 派生**：`_JWT_SECRET` 由密码原文改为 `hashlib.pbkdf2_hmac('sha256', 密码, b'token-dashboard-jwt', 100000)`
   - ⚠️ **副作用**：本次部署（2026-09-03 22:5x）后所有现存登录态失效，各用户需重新登录一次（一次性代价）
3. **R3 Cookie 动态 Secure**：登录/登出 Set-Cookie 检测 `X-Forwarded-Proto: https` 或 `CF-Connecting-IP`（Cloudflare Tunnel 特征）时追加 `; Secure`；本地 http://127.0.0.1:18888 不加——对焦虾特别标注禁止一刀切（会使本地登录失效）

**恢复方法**：git 回滚本次改动即可；注意 R2 回滚后 JWT 密钥还原，同样会触发一次全员重新登录

**决策来源**：对焦虾第 1 轮审核红色项（v5 报告 2026-07-22 Y1-Y3 欠账升级，规则"欠账不消不得 pass"）+ CEO 预授权「red 则按流程修复重审」

**执行人**：基围虾（CTO）

### 2026-09-11 07:58 — Y1修复04:00窗口验证通过（跨天观察兑现）
今晨04:00网关重启窗口实测：WS断连2次（04:00:04/04:00:14，重启窗口正常现象）→重连完成→无sync失败/状态丢失异常记录；服务进程稳定（PID 5774自01:38维修启动后持续存活跨过04:00窗口）。Y1修复（sync失败不清空活动状态）验证通过，0911维修全部收尾。
