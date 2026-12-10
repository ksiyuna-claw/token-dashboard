# 🦐 Token & Agent Dashboard

> **[中文](README.md) | [English](README_EN.md)**

一个轻量、零外部 Web 框架依赖（纯 Python 标准库 + 单页前端）的 **AI API 额度与多 Agent 运行状态监控看板**。支持自动发现本地配置、拖拽排序、分组刷新与优雅降级，开箱即用。

> **开源版说明（v2.0）**：本仓库为脱敏、通用化重构后的开源发行版，聚焦于「多模型额度与费用监控 + 多 Agent 状态 + 本机系统健康 + 定时任务总览」，已移除私有业务工作流与内部路径硬编码，任何 macOS / Linux 用户均可直接配置使用。

---

## ✨ 核心功能

| 模块 | 能力说明 |
|---|---|
| **💳 额度与费用监控** | 统一聚合多个 AI 模型与算力平台额度/余额：OpenClaw、Codex、Antigravity（含本地快照与副号）、Kimi Coding Plan、智谱 GLM（国内/海外）、DeepSeek、OpenRouter、MiniMax、RunPod、Google Colab、Google Flow、GCP Billing、腾讯云账单等。支持卡片拖拽排序、自动组定时刷新与手动组按需刷新。 |
| **📊 运营监控** | 实时展示多 Agent 在线/工作/空闲状态与活动流、本机 CPU / 内存 / Swap / 磁盘 / 系统负载健康状态。 |
| **📂 活跃项目扫盘** | 只读扫描你配置的本地项目目录中的 `项目状态.md`，自动汇总项目进度与最后更新时间。 |
| **⚙️ 定时任务与系统监控** | 自动聚合 `crontab`、macOS `launchctl`、`openclaw cron` 以及自定义后台进程状态，一览全机自动化任务。 |
| **📮 Agent 意见箱** | 只读展示由各 AI Agent 沉淀的待审规则建议（`待审规则建议.md`）与按月归档记录（`已审归档/YYYY-MM.md`），方便统一复盘与采纳。 |
| **🔐 可选公网认证** | 默认仅监听 `127.0.0.1:18888`；如需配合 Cloudflare Tunnel / Nginx 暴露外网，可通过 `.env` 或环境变量启用 JWT 登录保护与 `DASHBOARD_ALLOWED_ORIGINS` 白名单。 |

---

## 🚀 快速上手

### 1. 环境要求
- Python **3.10+**（仅使用标准库，无需安装 Flask / FastAPI）
- macOS 或 Linux（系统健康与 `launchctl` 发现针对 macOS 深度优化，Linux 下自动降级）

### 2. 克隆与配置
```bash
git clone https://github.com/ksiyuna-claw/token-dashboard.git
cd token-dashboard
cp config.example.json config.json
```
按需编辑 `config.json`（不使用的平台留空或删除对应字段即可，看板会自动隐藏未配置项）：

```json
{
  "zhipu": {
    "overseas_key": "",
    "domestic_key": ""
  },
  "deepseek_key": "",
  "openrouter_key": "",
  "runpod_key": "",
  "google_colab": {
    "enabled": false,
    "label": "Google Colab"
  },
  "project_roots": [
    { "label": "Projects", "path": "~/projects" }
  ]
}
```

### 3. 启动看板
```bash
python3 token_dashboard_server.py
```
浏览器打开：`http://127.0.0.1:18888`

### 4. 常用环境变量（可选）

| 变量名 | 默认值 | 说明 |
|---|---|---|
| `DASHBOARD_HOST` | `127.0.0.1` | 监听地址（如需局域网访问可设为 `0.0.0.0`） |
| `DASHBOARD_PORT` | `18888` | 监听端口 |
| `DASHBOARD_USER` | `admin` | 公网访问登录用户名 |
| `DASHBOARD_PASSWORD` | 空（仅本机直连） | 设置后启用登录认证（也可写在同目录 `.env` 的 `DASHBOARD_PASSWORD=...`） |
| `DASHBOARD_ALLOWED_ORIGINS` | 本地地址 | 允许的跨域/公网 Origin（逗号分隔，如 `https://dash.example.com`） |
| `DASHBOARD_EXTRA_DISK_PATH` | 空 | 可选：额外监控的外置盘/数据盘挂载路径（如 `/Volumes/Data`） |
| `DASHBOARD_OPS_ROOT` | 空 | 可选：外部运维状态 JSON 目录 |
| `DASHBOARD_SUGGESTION_BOX_DIR` | `./suggestion_box` | 可选：Agent 意见箱目录（含 `待审规则建议.md` 与 `已审归档/`） |

---

## 🏗️ 项目架构

```text
token-dashboard/
├── token_dashboard_server.py   # 主 HTTP 服务与路由入口
├── dashboard_quota.py          # 多供应商发现、缓存兜底与额度查询引擎
├── dashboard_flow.py           # Google Flow 积分读取适配
├── dashboard_health.py         # 本机 CPU / 内存 / Swap / 磁盘健康采集
├── dashboard_activity.py       # Agent 实时活动监听
├── dashboard_background.py     # 后台工作进程状态追踪
├── dashboard_status.py         # Agent 状态汇总
├── dashboard_projects.py       # 活跃项目只读扫盘解析
├── dashboard_suggestions.py    # Agent 意见箱与月度归档解析
├── dashboard_ops.py            # 定时任务（cron / launchd）与运维状态采集
├── dashboard_auth.py           # JWT 无状态认证与登录限流
├── dashboard_static.py         # 静态页面发布
├── templates/
│   └── token_dashboard.html    # 单页前端（零构建依赖）
└── config.example.json         # 通用配置模板
```

---

## 🔒 安全与隐私

- `config.json`、`.env`、`data/`、`*.log` 均已加入 `.gitignore`，**切勿将任何 API Key 或凭证提交到版本库**。
- 默认仅绑定 `127.0.0.1`，不对外网暴露；若需外网访问，请务必配置强密码 `DASHBOARD_PASSWORD` 并通过 HTTPS 反向代理访问。

---

## 👤 关于作者

由 **匡思禹（虾厂 / Shrimp Factory）** 维护与开源。
- 📺 抖音：**[匡思禹聊IP](https://www.douyin.com/user/MS4wLjABAAAAUfMmi-qPvPHyMp74QJRtrBR0QF5lkExKPctqvzhFf0k)**（抖音号 `1757785169`）
- 🌐 个人主页：**[kuangsiyu.com](https://kuangsiyu.com)**
- 🦐 更多 AI Agent 实战工具与 Skills：**[github.com/ksiyuna-claw](https://github.com/ksiyuna-claw)**

## 📄 License

[MIT License](LICENSE)
