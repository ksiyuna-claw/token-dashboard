# 🦐 Token & Agent Dashboard

> **[中文](README.md) | [English](README_EN.md)**

A lightweight, zero-framework (pure Python standard library + single-file frontend) **AI API Quota & Multi-Agent Status Dashboard**. Built for developers running multiple LLM providers, coding agents, and local automation workflows.

> **Open-Source Edition (v2.0)**: Refactored and sanitized for general use. Focuses on multi-provider quota/billing monitoring, multi-agent real-time status, host system health, and scheduled task discovery — with zero hardcoded personal paths or private workflows.

---

## ✨ Key Features

| Module | Highlights |
|---|---|
| **💳 Quota & Billing** | Aggregates usage/balances across OpenClaw, Codex, Antigravity, Kimi Coding Plan, Zhipu GLM, DeepSeek, OpenRouter, MiniMax, RunPod, Google Colab, Google Flow, GCP Billing, Tencent Cloud Billing, and more. Supports drag-to-reorder cards, auto-refresh groups, and manual on-demand refresh. |
| **📊 Operations Monitor** | Live multi-agent status (working / idle / waiting), activity feed, and host health metrics (CPU, Memory, Swap, Disk, Load Average). |
| **📂 Active Projects Scanner** | Read-only scanner for project status markdown files (`项目状态.md`) across configurable local directories. |
| **⚙️ Scheduled Tasks & Ops** | Unified overview of `crontab`, macOS `launchctl`, `openclaw cron`, and custom background processes. |
| **📮 Agent Suggestion Box** | Read-only viewer for agent-submitted workflow proposals (`待审规则建议.md`) and monthly Markdown archives (`已审归档/YYYY-MM.md`). |
| **🔐 Optional Auth** | Binds to `127.0.0.1:18888` by default. Supports stateless JWT authentication and `DASHBOARD_ALLOWED_ORIGINS` when exposed behind a reverse proxy or Cloudflare Tunnel. |

---

## 🚀 Quick Start

### 1. Requirements
- Python **3.10+** (standard library only — no external web framework required)
- macOS or Linux (optimized for macOS; gracefully degrades on Linux)

### 2. Clone & Configure
```bash
git clone https://github.com/ksiyuna-claw/token-dashboard.git
cd token-dashboard
cp config.example.json config.json
```
Edit `config.json` and fill in only the providers you use (leave unused fields empty — the dashboard automatically hides unconfigured cards).

### 3. Run
```bash
python3 token_dashboard_server.py
```
Open `http://127.0.0.1:18888` in your browser.

### 4. Environment Variables (Optional)

| Variable | Default | Description |
|---|---|---|
| `DASHBOARD_HOST` | `127.0.0.1` | Bind address (set `0.0.0.0` for LAN access) |
| `DASHBOARD_PORT` | `18888` | HTTP listen port |
| `DASHBOARD_USER` | `admin` | Login username for remote access |
| `DASHBOARD_PASSWORD` | *(empty)* | Enables JWT login when set (can also be placed in `.env`) |
| `DASHBOARD_ALLOWED_ORIGINS` | localhost | Comma-separated allowed origins (e.g. `https://dash.example.com`) |
| `DASHBOARD_EXTRA_DISK_PATH` | *(empty)* | Optional extra volume/disk mount path to monitor |
| `DASHBOARD_OPS_ROOT` | *(empty)* | Optional external ops status JSON directory |
| `DASHBOARD_SUGGESTION_BOX_DIR` | `./suggestion_box` | Optional directory containing Markdown suggestion box & monthly archives |

---

## 🔒 Security & Privacy

- `config.json`, `.env`, `data/`, and `*.log` are excluded via `.gitignore`. Never commit API keys or credentials.
- Defaults to `127.0.0.1` loopback binding. If exposing over the internet, always set a strong `DASHBOARD_PASSWORD` and serve behind HTTPS.

---

## 👤 Author

Maintained by **Kuang Siyu (Shrimp Factory)**.
- 📺 Douyin: **[匡思禹聊IP](https://www.douyin.com/user/MS4wLjABAAAAUfMmi-qPvPHyMp74QJRtrBR0QF5lkExKPctqvzhFf0k)** (ID: `1757785169`)
- 🌐 Website: **[kuangsiyu.com](https://kuangsiyu.com)**
- 🦐 More AI Agent tools & skills: **[github.com/ksiyuna-claw](https://github.com/ksiyuna-claw)**

## 📄 License

[MIT License](LICENSE)
