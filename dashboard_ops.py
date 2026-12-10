"""系统运维总控只读采集与自启动/定时任务辅助模块。

只读读取外部运维系统落盘真源：
- ops_profile.json（全厂运维配置与 OpenClaw 开关）
- logs/health_check_latest.json（15 分钟健康巡检结果）
- logs/cloud_backup_state.json（统一三阶段云端备份状态）
- logs/du_snapshot.json / du_snapshot.prev.json（每日全厂磁盘快照）

并提供 LaunchAgent 分组与 StartCalendarInterval 中文格式化工具。
"""

from datetime import datetime, timezone, timedelta
import json
import os

DEFAULT_OPS_ROOT = os.environ.get('DASHBOARD_OPS_ROOT', '')
_TZ_BJ = timezone(timedelta(hours=8))

_WEEKDAY_CN = {
    0: '日',
    1: '一',
    2: '二',
    3: '三',
    4: '四',
    5: '五',
    6: '六',
    7: '日',
}

# LaunchAgent 归属分组定义（对照 OpenClaw退场停工操作清单.md）
LAUNCH_GROUP_META = {
    'core': {'label': '基础设施', 'order': 0},
    'openclaw': {'label': 'OpenClaw 专属', 'order': 1},
    'business': {'label': '业务项目服务', 'order': 2},
    'third_party': {'label': '第三方服务', 'order': 3},
}

_CORE_INFRA_LABELS = {
    'com.openclaw.token-dashboard',
    'com.openclaw.cloudflared',
    'ai.openclaw.monitor-selfcheck',
    'io.github.clash-verge-rev.clash-verge-rev',
}

_OPENCLAW_ONLY_LABELS = {
    'ai.openclaw.gateway',
    'com.shrimp.zhipu-asr-proxy',
}

_BUSINESS_LABELS = {
    'ai.openclaw.heima-site',
    'com.openclaw.guoxue-bot',
}


def classify_launch_agent(label):
    """返回 LaunchAgent 的分组信息：(group_key, group_label, group_order, is_core_infra)。"""
    name = str(label or '').strip()
    if name in _CORE_INFRA_LABELS:
        meta = LAUNCH_GROUP_META['core']
        return 'core', meta['label'], meta['order'], True
    if name in _OPENCLAW_ONLY_LABELS:
        meta = LAUNCH_GROUP_META['openclaw']
        return 'openclaw', meta['label'], meta['order'], False
    if name in _BUSINESS_LABELS or name.startswith('local.jgy-'):
        meta = LAUNCH_GROUP_META['business']
        return 'business', meta['label'], meta['order'], False
    meta = LAUNCH_GROUP_META['third_party']
    return 'third_party', meta['label'], meta['order'], False


def format_calendar_interval(cal):
    """将 plist 的 StartCalendarInterval 转为人类可读中文描述。"""
    if not cal:
        return None
    items = cal if isinstance(cal, list) else [cal]
    dicts = [x for x in items if isinstance(x, dict)]
    if not dicts:
        return None

    # 多个按分钟触发（例如每小时 :07/:22/:37/:52）
    if len(dicts) > 1 and all(
        set(d.keys()) == {'Minute'} and isinstance(d.get('Minute'), int)
        for d in dicts
    ):
        mins = sorted(d['Minute'] for d in dicts)
        min_str = '/'.join(f':{m:02d}' for m in mins)
        return f'定时（每小时 {min_str}）'

    # 单个条目
    if len(dicts) == 1:
        d = dicts[0]
        minute = d.get('Minute')
        hour = d.get('Hour')
        weekday = d.get('Weekday')
        day = d.get('Day')
        time_part = None
        if isinstance(hour, int) and isinstance(minute, int):
            time_part = f'{hour:02d}:{minute:02d}'
        elif isinstance(hour, int):
            time_part = f'{hour:02d}:00'
        elif isinstance(minute, int):
            time_part = f'每小时 :{minute:02d}'

        if isinstance(weekday, int):
            wd = _WEEKDAY_CN.get(weekday, str(weekday))
            return f'定时（每周{wd} {time_part or ""}）'.replace(' ）', '）')
        if isinstance(day, int):
            return f'定时（每月{day}日 {time_part or ""}）'.replace(' ）', '）')
        if isinstance(hour, int):
            return f'定时（每天 {time_part}）'
        if isinstance(minute, int):
            return f'定时（{time_part}）'

    return f'定时（{len(dicts)} 个日程）'


def _read_json_file(path):
    """安全只读读取 JSON 文件，不存在或损坏返回 None。"""
    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError, TypeError):
        return None


def _parse_datetime(value):
    """解析常见北京时间格式（YYYY-MM-DD HH:MM:SS 或 ISO8601），失败返回 None。"""
    if not value or not isinstance(value, str):
        return None
    s = value.strip()
    if not s:
        return None
    if s.endswith('Z'):
        s = s[:-1] + '+00:00'
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=_TZ_BJ)
        return dt
    except ValueError:
        pass
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%dT%H:%M:%S%z'):
        try:
            dt = datetime.strptime(s, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=_TZ_BJ)
            return dt
        except ValueError:
            continue
    return None


def _fmt_bj_short(dt):
    if dt is None:
        return ''
    return dt.astimezone(_TZ_BJ).strftime('%m-%d %H:%M')


def collect_ops_overview(ops_root=DEFAULT_OPS_ROOT, now_ts=None):
    """汇总全厂运维总控台只读状态。所有文件缺失或损坏时均降级返回结构化字典，不抛异常。"""
    now_dt = (
        datetime.fromtimestamp(now_ts, tz=_TZ_BJ)
        if now_ts is not None
        else datetime.now(tz=_TZ_BJ)
    )
    today_str = now_dt.strftime('%Y-%m-%d')

    profile_raw = _read_json_file(os.path.join(ops_root, 'ops_profile.json'))
    health_raw = _read_json_file(os.path.join(ops_root, 'logs', 'health_check_latest.json'))
    backup_raw = _read_json_file(os.path.join(ops_root, 'logs', 'cloud_backup_state.json'))
    du_raw = _read_json_file(os.path.join(ops_root, 'logs', 'du_snapshot.json'))
    du_prev_raw = _read_json_file(os.path.join(ops_root, 'logs', 'du_snapshot.prev.json'))

    # 1. ops_profile.json
    backup_cfg = (profile_raw or {}).get('backup') or {}
    profile = {
        'available': profile_raw is not None,
        'owner': str((profile_raw or {}).get('owner') or 'T3 (外部运维系统)'),
        'openclawEnabled': bool((profile_raw or {}).get('openclaw_enabled', True)),
        'backupSchedule': str(backup_cfg.get('schedule') or '07:00 daily'),
        'includeOpenclawGitRepo': bool(backup_cfg.get('include_openclaw_git_repo', True)),
        'updatedAt': str((profile_raw or {}).get('updated_at') or ''),
    }

    # 2. health_check_latest.json
    hc_services = []
    hc_failed = 0
    hc_stale = False
    hc_age_min = None
    hc_run_time = ''
    hc_run_short = ''
    hc_all_ok = False
    hc_summary = ''
    hc_clean_runs = 0
    hc_last_issue = ''
    hc_issues = []
    hc_service_map = {}

    if health_raw is not None:
        hc_run_time = str(health_raw.get('run_time') or '')
        hc_dt = _parse_datetime(hc_run_time)
        if hc_dt is not None:
            hc_age_min = max(0, int((now_dt - hc_dt).total_seconds() // 60))
            hc_stale = hc_age_min > 35
            hc_run_short = _fmt_bj_short(hc_dt)
        raw_services = health_raw.get('services')
        if isinstance(raw_services, dict):
            for key, val in raw_services.items():
                if not isinstance(val, dict):
                    continue
                ok = bool(val.get('ok'))
                item = {
                    'key': str(key),
                    'ok': ok,
                    'status': str(val.get('status') or ('正常' if ok else '异常')),
                    'msg': str(val.get('msg') or ''),
                }
                hc_services.append(item)
                hc_service_map[str(key)] = item
                if not ok:
                    hc_failed += 1
            # 异常项排前面
            hc_services.sort(key=lambda s: (0 if not s['ok'] else 1, s['key']))
        hc_all_ok = bool(health_raw.get('all_ok')) and hc_failed == 0
        hc_summary = str(health_raw.get('ok_summary') or '')
        try:
            hc_clean_runs = int(health_raw.get('consecutive_clean_runs') or 0)
        except (TypeError, ValueError):
            hc_clean_runs = 0
        hc_last_issue = str(health_raw.get('last_issue_time') or '')
        raw_issues = health_raw.get('issues')
        if isinstance(raw_issues, list):
            hc_issues = [str(x) for x in raw_issues if x]

    health_check = {
        'available': health_raw is not None,
        'runTime': hc_run_time,
        'runTimeShort': hc_run_short,
        'ageMinutes': hc_age_min,
        'stale': hc_stale,
        'allOk': hc_all_ok,
        'okSummary': hc_summary,
        'consecutiveCleanRuns': hc_clean_runs,
        'lastIssueTime': hc_last_issue,
        'totalChecks': len(hc_services),
        'failedChecks': hc_failed,
        'issues': hc_issues,
        'services': hc_services,
    }

    # 3. 统一清理与磁盘快照 (06:55)
    du_ts = str((du_raw or {}).get('timestamp') or '')
    du_dt = _parse_datetime(du_ts)
    du_ran_today = bool(du_dt is not None and du_dt.astimezone(_TZ_BJ).strftime('%Y-%m-%d') == today_str)
    dirs_kb = (du_raw or {}).get('dirs_kb') if isinstance((du_raw or {}).get('dirs_kb'), dict) else {}
    prev_dirs_kb = (du_prev_raw or {}).get('dirs_kb') if isinstance((du_prev_raw or {}).get('dirs_kb'), dict) else {}
    total_kb = dirs_kb.get('total')
    prev_total_kb = prev_dirs_kb.get('total')
    total_gb = round(total_kb / 1048576.0, 2) if isinstance(total_kb, (int, float)) else None
    delta_mb = (
        round((total_kb - prev_total_kb) / 1024.0, 1)
        if isinstance(total_kb, (int, float)) and isinstance(prev_total_kb, (int, float))
        else None
    )
    hc_cleanup = hc_service_map.get('cleanup')
    cleanup_ok = bool(hc_cleanup['ok']) if hc_cleanup else (du_raw is not None)
    cleanup = {
        'available': du_raw is not None or hc_cleanup is not None,
        'timestamp': du_ts,
        'timeShort': _fmt_bj_short(du_dt),
        'ranToday': du_ran_today,
        'totalGB': total_gb,
        'deltaMB': delta_mb,
        'ok': cleanup_ok,
        'msg': (hc_cleanup or {}).get('msg') or ('今日已生成磁盘快照' if du_ran_today else '等待今日 06:55 执行'),
    }

    # 4. 统一三阶段备份 (07:00)
    gh_dt = None
    cos_dt = None
    repo_count = 0
    source_count = 0
    cos_enabled = False
    backup_updated_dt = None

    if backup_raw is not None:
        backup_updated_dt = _parse_datetime(backup_raw.get('updated_at'))
        cos_enabled = bool(backup_raw.get('cos_enabled', False))
        gh = backup_raw.get('github') if isinstance(backup_raw.get('github'), dict) else {}
        gh_dt = _parse_datetime(gh.get('last_success_at'))
        repos = gh.get('repos') if isinstance(gh.get('repos'), dict) else {}
        repo_count = len(repos)
        for rinfo in repos.values():
            if isinstance(rinfo, dict):
                rdt = _parse_datetime(rinfo.get('last_success_at'))
                if rdt and (gh_dt is None or rdt > gh_dt):
                    gh_dt = rdt

        cos = backup_raw.get('cos') if isinstance(backup_raw.get('cos'), dict) else {}
        cos_dt = _parse_datetime(cos.get('last_success_at'))
        sources = cos.get('sources') if isinstance(cos.get('sources'), dict) else {}
        source_count = len(sources)
        for sinfo in sources.values():
            if isinstance(sinfo, dict):
                sdt = _parse_datetime(sinfo.get('last_success_at'))
                if sdt and (cos_dt is None or sdt > cos_dt):
                    cos_dt = sdt

    latest_backup_dt = max(
        [d for d in (gh_dt, cos_dt, backup_updated_dt) if d is not None],
        default=None,
    )
    backup_age_hours = (
        round(max(0.0, (now_dt - latest_backup_dt).total_seconds() / 3600.0), 1)
        if latest_backup_dt is not None
        else None
    )
    hc_backup = hc_service_map.get('cloud_backup')
    if hc_backup is not None:
        backup_ok = bool(hc_backup['ok'])
        backup_stale = not backup_ok
        backup_msg = hc_backup.get('msg') or ''
    else:
        backup_stale = bool(backup_age_hours is not None and backup_age_hours > 26.0)
        backup_ok = backup_raw is not None and not backup_stale
        backup_msg = '云端备份新鲜度正常' if backup_ok else '备份状态待确认'

    backup = {
        'available': backup_raw is not None or hc_backup is not None,
        'schedule': profile['backupSchedule'],
        'cosEnabled': cos_enabled,
        'githubLastShort': _fmt_bj_short(gh_dt),
        'cosLastShort': _fmt_bj_short(cos_dt),
        'latestShort': _fmt_bj_short(latest_backup_dt),
        'ageHours': backup_age_hours,
        'repoCount': repo_count,
        'sourceCount': source_count,
        'stale': backup_stale,
        'ok': backup_ok,
        'msg': backup_msg,
    }

    # 汇总运维总控告警数
    alert_count = hc_failed
    if health_check['available'] and hc_stale:
        alert_count += 1
    if backup['available'] and not backup['ok'] and hc_backup is None:
        # 若 hc_backup 存在且为 False，已计入 hc_failed，避免重复计数
        alert_count += 1

    return {
        'available': any(x is not None for x in (profile_raw, health_raw, backup_raw, du_raw)),
        'profile': profile,
        'healthCheck': health_check,
        'cleanup': cleanup,
        'backup': backup,
        'alertCount': alert_count,
    }
