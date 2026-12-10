"""Provider quota discovery, caching, and upstream/local snapshot adapters."""
import base64
import datetime
import fcntl
import hashlib
import hmac
import json
import math
import os
import pty
import re
import select
import signal
import struct
import termios
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import quote, urlencode

from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from dashboard_flow import FLOW_URL, read_flow_credits

MANUAL_QUOTA_IDS = frozenset({'google_flow', 'google_billing', 'google_billing_primary', 'tencent_billing', 'kimi'})
_manual_locks = {pid: threading.Lock() for pid in MANUAL_QUOTA_IDS}
_manual_last_attempt = {}

QUOTA_CACHE_TTL = 60
GCP_BILLING_CACHE_TTL = 600
GCP_BILLING_DEFAULT_DATASET = 'billing_export'
TENCENT_BILLING_CACHE_TTL = 300
ANTIGRAVITY_REFRESH_COOLDOWN = 15
ANTIGRAVITY_REFRESH_TIMEOUT = 15
ANTIGRAVITY_SNAPSHOT_TTL = 300
_SAFE_BQ_IDENT_RE = re.compile(r'^[A-Za-z0-9_]+$')
_SAFE_GCP_PROJECT_RE = re.compile(r'^[a-z][a-z0-9-]{4,61}[a-z0-9]$')

_PROXY_HANDLER = urllib.request.ProxyHandler({
    'http': 'http://127.0.0.1:7890',
    'https': 'http://127.0.0.1:7890',
})
_PROXY_OPENER = urllib.request.build_opener(_PROXY_HANDLER)
_DIRECT_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

PROVIDER_QUOTA_API = {
    'open.bigmodel.cn': ('https://open.bigmodel.cn/api/monitor/usage/quota/limit', 'zhipu_quota'),
    'api.z.ai': ('https://api.z.ai/api/monitor/usage/quota/limit', 'zhipu_quota'),
    'api.deepseek.com': ('https://api.deepseek.com/user/balance', 'deepseek_balance'),
    'api.moonshot.cn': ('https://api.moonshot.cn/v1/users/me/balance', 'kimi_balance'),
    'api.kimi.com': ('https://api.kimi.com/coding/v1/usages', 'kimi_coding_plan'),
    'api.neuro-spark.ai': ('https://api.neuro-spark.ai/v1/usage', 'neurospark_usage'),
}

PROVIDER_LABELS = {
    'zhipu': '智谱 BigModel（国内）',
    'zai': '智谱 BigModel（海外）',
    'deepseek': 'DeepSeek',
    'neurospark': 'NeuroSpark（Claude/GLM中转）',
    'kimi': 'Kimi（Moonshot）',
}

HIDDEN_PROVIDERS = {'zai'}

_quota_cache = {}
_quota_cache_lock = threading.Lock()
_ag_refresh_lock = threading.Lock()
_ag_last_refresh_ts = 0.0
_ag_retry_after = 0.0
_gcp_token_cache = {}
_gcp_token_lock = threading.Lock()


def is_finite_number(value):
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


def codex_valid_pct(value):
    """Validate Codex usage percentage as a finite non-negative number."""
    return is_finite_number(value) and value >= 0


class QuotaCache:
    """Thread-safe TTL cache with stale fallback on upstream failure."""

    def __init__(self, ttl_seconds=QUOTA_CACHE_TTL, store=None, lock=None):
        self.ttl_seconds = ttl_seconds
        self._store = _quota_cache if store is None else store
        self._lock = _quota_cache_lock if lock is None else lock
        self._provider_locks = {}

    def get_or_fetch(self, provider_id, fetcher, timeout_label='上游API', *, force=False):
        with self._lock:
            provider_lock = self._provider_locks.setdefault(provider_id, threading.Lock())
        # Only one upstream request per provider, including across browser tabs.
        with provider_lock:
            return self._read(provider_id, fetcher, timeout_label, force)

    def _read(self, provider_id, fetcher, timeout_label, force):
        with self._lock:
            stale = self._store.get(provider_id)
        ttl = min(self.ttl_seconds, 3) if force else self.ttl_seconds
        if stale and time.time() - stale[0] < ttl:
            return 200, dict(stale[1], quotaFetchedAt=int(stale[0] * 1000))

        try:
            data = fetcher()
            if not isinstance(data, dict) or data.get('error'):
                raise ValueError('供应商返回异常')
            now = time.time()
            with self._lock:
                self._store[provider_id] = (now, data)
            return 200, dict(data, quotaFetchedAt=int(now * 1000))
        except (urllib.error.URLError, TimeoutError) as exc:
            if stale:
                fallback = dict(stale[1], cached=True, quotaFetchedAt=int(stale[0] * 1000))
                return 200, fallback
            return 504, {'error': f'{timeout_label}超时: {exc}' if timeout_label != '上游API' else '上游API超时', 'cached': False}
        except Exception as exc:
            if stale:
                fallback = dict(stale[1], cached=True, quotaFetchedAt=int(stale[0] * 1000))
                return 200, fallback
            msg = str(exc)
            if 'imeout' in msg or 'timed out' in msg:
                return 504, {'error': f'{timeout_label}超时: {msg}', 'cached': False}
            return 502, {'error': msg, 'cached': False}


_DEFAULT_CACHE = QuotaCache()
_GCP_BILLING_CACHE = QuotaCache(ttl_seconds=GCP_BILLING_CACHE_TTL)
_TENCENT_BILLING_CACHE = QuotaCache(ttl_seconds=TENCENT_BILLING_CACHE_TTL)


def load_project_config(project_dir):
    """Load token-dashboard config.json once, returning {} on failure."""
    cfg_path = os.path.join(project_dir, 'config.json')
    try:
        with open(cfg_path, encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _load_auth_keys(auth_profiles_path):
    try:
        with open(auth_profiles_path, encoding='utf-8') as f:
            data = json.load(f)
        result = {}
        for pid, profile in data.get('profiles', {}).items():
            provider = pid.split(':')[0]
            key = profile.get('key', '')
            if key:
                result[provider] = key
        return result
    except Exception:
        return {}


def get_providers(
    openclaw_json_path,
    auth_profiles_path,
    project_dir,
    codex_auth_path=None,
    colab_bin=None,
):
    """Collect active quota providers in display order."""
    codex_auth_path = codex_auth_path or os.path.expanduser('~/.codex/auth.json')
    try:
        with open(openclaw_json_path, encoding='utf-8') as f:
            cfg = json.load(f)
        providers_cfg = cfg.get('models', {}).get('providers', {})
        auth_keys = _load_auth_keys(auth_profiles_path)
        result = []

        for pid, p in providers_cfg.items():
            if pid in HIDDEN_PROVIDERS:
                continue
            base_url = p.get('baseUrl', '')
            api_key = p.get('apiKey', '') or auth_keys.get(pid, '')
            quota_api, quota_type = None, None
            if pid == 'kimi':
                quota_api, quota_type = PROVIDER_QUOTA_API.get('api.kimi.com')
            if not quota_api:
                for host, (url, qtype) in PROVIDER_QUOTA_API.items():
                    if host in base_url:
                        quota_api, quota_type = url, qtype
                        break
            if not quota_api and quota_type != 'no_quota':
                continue
            if not api_key or len(api_key) < 10:
                continue
            result.append({
                'id': pid,
                'label': PROVIDER_LABELS.get(pid, pid),
                'baseUrl': base_url,
                'apiKey': api_key,
                'quotaApi': quota_api,
                'quotaType': quota_type,
            })

        proj_cfg = load_project_config(project_dir)

        gcp_cfg = proj_cfg.get('gcp_billing') if isinstance(proj_cfg.get('gcp_billing'), dict) else {}
        gcp_sa_path = gcp_cfg.get('sa_path') or os.path.join(project_dir, 'data', 'gcp_billing_sa.json')
        gcp_dataset = gcp_cfg.get('dataset') or GCP_BILLING_DEFAULT_DATASET

        gcp_primary_cfg = proj_cfg.get('gcp_billing_primary') if isinstance(proj_cfg.get('gcp_billing_primary'), dict) else {}
        gcp_primary_project_id = str(gcp_primary_cfg.get('project_id') or '').strip()
        gcp_primary_sa_default = os.path.join(project_dir, 'data', 'gcp_billing_sa_secondary.json')
        gcp_fallback_sa = os.path.join(project_dir, 'data', 'gcp_billing_sa.json')
        if gcp_primary_cfg.get('sa_path'):
            gcp_primary_sa_path = gcp_primary_cfg.get('sa_path')
        elif os.path.isfile(gcp_primary_sa_default):
            gcp_primary_sa_path = gcp_primary_sa_default
        elif gcp_primary_project_id and os.path.isfile(gcp_fallback_sa):
            gcp_primary_sa_path = gcp_fallback_sa
        else:
            gcp_primary_sa_path = ''
        gcp_primary_dataset = gcp_primary_cfg.get('dataset') or GCP_BILLING_DEFAULT_DATASET
        has_gcp_primary = isinstance(gcp_primary_sa_path, str) and bool(gcp_primary_sa_path) and os.path.isfile(gcp_primary_sa_path)

        if isinstance(gcp_sa_path, str) and gcp_sa_path and os.path.isfile(gcp_sa_path):
            default_gcp_label = 'Google Gemini（Paid API · Account 1）' if has_gcp_primary else 'Google Gemini（付费 API）'
            result.append({
                'id': 'google_billing',
                'label': gcp_cfg.get('label') or default_gcp_label,
                'baseUrl': 'https://console.cloud.google.com/billing',
                'apiKey': 'service-account',
                'quotaApi': 'bigquery',
                'quotaType': 'gcp_billing',
                'saPath': gcp_sa_path,
                'dataset': str(gcp_dataset),
            })

        if has_gcp_primary:
            primary_entry = {
                'id': 'google_billing_primary',
                'label': gcp_primary_cfg.get('label') or 'Google Gemini（Paid API · Account 2）',
                'baseUrl': 'https://console.cloud.google.com/billing',
                'apiKey': 'service-account',
                'quotaApi': 'bigquery',
                'quotaType': 'gcp_billing',
                'saPath': gcp_primary_sa_path,
                'dataset': str(gcp_primary_dataset),
            }
            if gcp_primary_project_id:
                primary_entry['projectId'] = gcp_primary_project_id
            result.append(primary_entry)

        tc_cfg = proj_cfg.get('tencent_billing') if isinstance(proj_cfg.get('tencent_billing'), dict) else {}
        tc_sid = tc_cfg.get('secret_id') or ''
        tc_skey = tc_cfg.get('secret_key') or ''
        if isinstance(tc_sid, str) and len(tc_sid) >= 10 and isinstance(tc_skey, str) and len(tc_skey) >= 10:
            result.append({
                'id': 'tencent_billing',
                'label': tc_cfg.get('label') or 'Tencent Cloud Billing',
                'baseUrl': 'https://console.cloud.tencent.com/expense',
                'apiKey': 'tc3-credentials',
                'quotaApi': 'https://billing.tencentcloudapi.com',
                'quotaType': 'tencent_billing',
                'secretId': tc_sid,
                'secretKey': tc_skey,
            })

        flow_account = proj_cfg.get('google_flow_account')
        if isinstance(flow_account, str) and '@' in flow_account:
            result.append({
                'id': 'google_flow', 'label': 'Google Flow', 'baseUrl': FLOW_URL,
                'quotaType': 'google_flow_credits', 'account': flow_account,
            })

        colab_cfg = proj_cfg.get('google_colab')
        colab_enabled = (colab_cfg is True) or (isinstance(colab_cfg, dict) and colab_cfg.get('enabled', True) is True)
        if colab_enabled:
            cfg_bin = colab_cfg.get('bin') if isinstance(colab_cfg, dict) else None
            resolved_colab = colab_bin if colab_bin is not None else (cfg_bin or shutil.which('colab') or os.path.expanduser('~/.local/bin/colab'))
            if isinstance(resolved_colab, str) and resolved_colab and os.path.isfile(resolved_colab) and os.access(resolved_colab, os.X_OK):
                colab_primary_cfg = proj_cfg.get('google_colab_primary') if isinstance(proj_cfg.get('google_colab_primary'), dict) else {}
                colab_adc_path = colab_primary_cfg.get('adc_path') or os.path.join(project_dir, 'data', 'colab_adc_primary.json')
                has_colab_primary = isinstance(colab_adc_path, str) and bool(colab_adc_path) and os.path.isfile(colab_adc_path)
                if has_colab_primary:
                    result.append({
                        'id': 'google_colab_primary',
                        'label': colab_primary_cfg.get('label') or 'Google Colab（Compute · Account 1）',
                        'baseUrl': 'https://colab.research.google.com',
                        'apiKey': 'local-cli-adc',
                        'quotaApi': 'colab-cli',
                        'quotaType': 'colab_usage',
                        'colabBin': resolved_colab,
                        'colabAuth': 'adc',
                        'adcPath': colab_adc_path,
                    })
                default_colab_label = 'Google Colab（Compute · Account 2）' if has_colab_primary else 'Google Colab（云卡算力）'
                colab_label = (colab_cfg.get('label') if isinstance(colab_cfg, dict) else None) or default_colab_label
                result.append({
                    'id': 'google_colab',
                    'label': colab_label,
                    'baseUrl': 'https://colab.research.google.com',
                    'apiKey': 'local-cli',
                    'quotaApi': 'colab-cli',
                    'quotaType': 'colab_usage',
                    'colabBin': resolved_colab,
                })

        rp_key = proj_cfg.get('runpod_key', '')
        if isinstance(rp_key, str) and len(rp_key) >= 10:
            result.append({
                'id': 'runpod',
                'label': 'RunPod GPU云（数字人口播）',
                'baseUrl': 'https://api.runpod.io',
                'apiKey': rp_key,
                'quotaApi': 'https://api.runpod.io/graphql',
                'quotaType': 'runpod_gpu',
            })

        try:
            with open(codex_auth_path, encoding='utf-8') as f:
                cd_tok = (json.load(f).get('tokens') or {}).get('access_token') or ''
            if isinstance(cd_tok, str) and len(cd_tok) >= 20:
                result.append({
                    'id': 'codex',
                    'label': 'Codex（ChatGPT订阅）',
                    'baseUrl': 'https://chatgpt.com',
                    'apiKey': 'oauth',
                    'quotaApi': 'https://chatgpt.com/backend-api/codex/usage',
                    'quotaType': 'codex_usage',
                })
        except Exception:
            pass

        secondary = proj_cfg.get('antigravity_secondary_account')
        secondary = secondary.strip().lower() if isinstance(secondary, str) else ''
        result.append({
            'id': 'antigravity',
            'label': 'Antigravity · 本地账号' if secondary else 'Antigravity（Google AI 订阅）',
            'baseUrl': 'https://antigravity.google',
            'apiKey': 'local-snapshot',
            'quotaApi': 'local-snapshot',
            'quotaType': 'antigravity_quota',
        })

        if secondary:
            result.append({
                'id': 'antigravity02', 'label': 'Antigravity02 · ' + secondary.split('@')[0],
                'baseUrl': 'https://antigravity.google', 'quotaType': 'antigravity_quota',
                'account': secondary,
            })

        th_key = proj_cfg.get('tikhub_key', '')
        if isinstance(th_key, str) and len(th_key) >= 20:
            result.append({
                'id': 'tikhub',
                'label': 'TikHub（社媒数据采集）',
                'baseUrl': 'https://api.tikhub.io',
                'apiKey': th_key,
                'quotaApi': 'https://api.tikhub.io/api/v1/tikhub/user/get_user_info',
                'quotaType': 'tikhub_balance',
            })

        first_order = {'codex': 0, 'antigravity': 1, 'antigravity02': 2}
        last_ids = {'deepseek'}
        result.sort(
            key=lambda p: (
                0 if p['id'] in first_order else 2 if p['id'] in last_ids else 1,
                first_order.get(p['id'], 0),
            )
        )
        return result
    except Exception:
        return []


def _parse_iso_ms(value):
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return int(dt.timestamp() * 1000)
    except Exception:
        return None


def _infer_antigravity_unit(bucket_id, reset_sec):
    low = bucket_id.lower()
    if any(k in low for k in ('week', '7d', 'weekly')):
        return 6
    if any(k in low for k in ('5h', '5-hour', 'five', 'short', 'rolling')):
        return 3
    if any(k in low for k in ('day', 'daily', '24h')):
        return 5
    if is_finite_number(reset_sec):
        if reset_sec > 86400:
            return 6
        if 0 < reset_sec <= 21600:
            return 3
        if 21600 < reset_sec <= 86400:
            return 5
    return 0


def _antigravity_bucket_label(bucket_id, unit):
    low = bucket_id.lower()
    family = None
    if 'gemini' in low and 'flash' in low:
        family = 'Gemini Flash'
    elif 'gemini' in low and 'pro' in low:
        family = 'Gemini Pro'
    elif 'gemini' in low:
        family = 'Gemini'
    elif 'claude' in low and 'gpt' in low:
        family = 'Claude / GPT'
    elif low.startswith('3p'):
        family = 'Claude/GPT'
    elif 'claude' in low:
        family = 'Claude'
    elif 'gpt' in low:
        family = 'GPT'
    elif 'third' in low or 'partner' in low:
        family = '第三方模型'

    unit_text = {3: '5小时窗口', 6: '周额度', 5: '日额度'}.get(unit, '')
    if family and unit_text:
        return f'{family} {unit_text}'
    if family:
        return family
    return bucket_id


def _antigravity_credit_label(bucket_id):
    low = bucket_id.lower()
    if 'credit' in low or 'g1' in low or 'ai' in low:
        return 'AI Credits 余额'
    return bucket_id


def fetch_antigravity(snapshot_path, now_ms=None, *, owner=None):
    """Pure read-only reader for the Antigravity CLI statusLine quota snapshot."""
    if not os.path.exists(snapshot_path):
        return 200, {
            'available': False,
            'reason': 'no_snapshot',
            'hint': '暂无额度快照',
        }

    try:
        with open(snapshot_path, encoding='utf-8') as f:
            raw = json.load(f)
    except Exception:
        return 502, {'error': 'Antigravity 快照格式异常'}

    if not isinstance(raw, dict) or not isinstance(raw.get('quota'), dict):
        return 502, {'error': 'Antigravity 快照格式异常'}

    if owner is not None and raw.get('owner') != owner:
        return 200, {'available': False, 'hint': '该账号暂无额度快照'}

    updated_at = raw.get('updatedAt')
    if not is_finite_number(updated_at) or updated_at <= 0:
        return 502, {'error': 'Antigravity 快照时间异常'}
    updated_at_ms = int(updated_at)
    cur_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    age_sec = max(0, int((cur_ms - updated_at_ms) / 1000))

    buckets = []
    credits = []
    for bucket_id, item in raw['quota'].items():
        if not isinstance(bucket_id, str) or not bucket_id or not isinstance(item, dict):
            continue
        if 'remaining_fraction' in item:
            frac = item.get('remaining_fraction')
            if not is_finite_number(frac) or not (0.0 <= float(frac) <= 1.0):
                continue
            reset_sec_raw = item.get('reset_in_seconds')
            reset_sec = int(round(float(reset_sec_raw))) if is_finite_number(reset_sec_raw) and reset_sec_raw >= 0 else None
            reset_at_ms = _parse_iso_ms(item.get('reset_time'))
            if reset_at_ms is not None and reset_at_ms <= 0:
                reset_at_ms = None
            if reset_at_ms is None and reset_sec is not None and reset_sec > 0:
                reset_at_ms = updated_at_ms + reset_sec * 1000
            unit = _infer_antigravity_unit(bucket_id, reset_sec)
            disabled = item.get('disabled') if isinstance(item.get('disabled'), bool) else False
            buckets.append({
                'id': bucket_id,
                'label': _antigravity_bucket_label(bucket_id, unit),
                'unit': unit,
                'usedPercent': round((1.0 - float(frac)) * 100, 1),
                'remainingFraction': float(frac),
                'resetAtMs': reset_at_ms,
                'resetInSeconds': reset_sec,
                'disabled': disabled,
            })
        elif 'remaining_amount' in item:
            amt = item.get('remaining_amount')
            if is_finite_number(amt) and float(amt) >= 0.0:
                credits.append({
                    'id': bucket_id,
                    'label': _antigravity_credit_label(bucket_id),
                    'remainingAmount': float(amt),
                })

    if not buckets and not credits:
        return 502, {'error': 'Antigravity 快照无有效配额字段'}

    unit_order = {3: 0, 6: 1, 5: 2, 0: 3}
    buckets.sort(
        key=lambda b: (
            0 if 'gemini' in b['id'].lower() else 1 if 'claude' in b['id'].lower() else 2,
            unit_order.get(b['unit'], 9),
            b['id'],
        )
    )

    plan_tier = raw.get('planTier') if isinstance(raw.get('planTier'), str) else ''
    source = raw.get('source') if isinstance(raw.get('source'), str) else 'antigravity-cli-statusline'
    return 200, {
        'available': True,
        'planTier': plan_tier,
        'updatedAt': updated_at_ms,
        'ageSec': age_sec,
        'buckets': buckets,
        'credits': credits,
        'source': source,
    }


def _wait_for_agy_snapshot(bin_path, snapshot_path, previous_ts, timeout_sec):
    """Keep an idle official CLI open until its statusLine publishes valid quota."""
    master, slave = pty.openpty()
    try:
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', 32, 120, 0, 0))
        env = {**os.environ, 'TERM': 'xterm-256color',
               'ANTIGRAVITY_QUOTA_SNAPSHOT_PATH': os.path.abspath(snapshot_path)}
        proc = subprocess.Popen([bin_path], stdin=slave, stdout=slave, stderr=slave,
                                start_new_session=True, env=env)
    except BaseException:
        os.close(master)
        raise
    finally:
        os.close(slave)
    try:
        deadline = time.monotonic() + timeout_sec
        while True:
            _, payload = fetch_antigravity(snapshot_path)
            if payload.get('available') and payload['updatedAt'] > previous_ts:
                return payload, None
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None, f'等待 agy 配额快照超时（{timeout_sec}s）'
            if proc.poll() is not None:
                return None, 'agy 已退出，未收到新快照'
            if select.select([master], [], [], min(0.15, remaining))[0]:
                # Drain TUI output without logging it or sending terminal input.
                os.read(master, 65536)
    finally:
        # Close terminal streams first so the idle TUI can exit on EOF.
        os.close(master)
        try:
            proc.wait(timeout=1)
        except subprocess.TimeoutExpired:
            proc.terminate()
            try:
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()


def refresh_antigravity_snapshot(
    snapshot_path,
    agy_bin=None,
    cooldown_sec=ANTIGRAVITY_REFRESH_COOLDOWN,
    timeout_sec=ANTIGRAVITY_REFRESH_TIMEOUT,
    now_fn=time.time,
    *,
    automatic=False,
):
    global _ag_last_refresh_ts, _ag_retry_after
    bin_path = agy_bin or shutil.which('agy') or os.path.expanduser('~/.local/bin/agy')
    with _ag_refresh_lock:
        status, previous = fetch_antigravity(snapshot_path)
        now = now_fn()
        hint = '显示上次快照' if previous.get('available') else '暂无可用配额快照'
        if automatic:
            if previous.get('available') and now * 1000 - previous['updatedAt'] < ANTIGRAVITY_SNAPSHOT_TTL * 1000:
                return status, previous
            if now < _ag_retry_after:
                return status, dict(previous, refreshError=f'暂未收到新快照，{hint}')

        elapsed = now - _ag_last_refresh_ts
        if _ag_last_refresh_ts and elapsed < cooldown_sec and previous.get('available'):
            return status, dict(previous, refreshed=False, snapshotUpdated=False, throttled=True,
                                cooldownRemainingSec=max(1, round(cooldown_sec - elapsed)))

        try:
            fresh, error = _wait_for_agy_snapshot(
                bin_path, snapshot_path, previous.get('updatedAt', 0), timeout_sec)
        except FileNotFoundError:
            fresh, error = None, '未找到 agy CLI 可执行文件'
        except OSError as exc:
            fresh, error = None, f'agy 执行失败（{exc.strerror}）'

        if fresh is not None:
            _ag_last_refresh_ts = now_fn()
            _ag_retry_after = 0.0
            return 200, dict(fresh, refreshed=True, snapshotUpdated=True, throttled=False, attempts=1)

        _ag_retry_after = now_fn() + cooldown_sec
        return status, dict(previous, refreshed=False, snapshotUpdated=False, throttled=False,
                            attempts=1, refreshError=f'{error}，{hint}')


_secondary_ag_lock = threading.Lock()
_secondary_ag_retry = {}


def _query_secondary_usage(account, tmp_dir):
    profile_id = hashlib.sha256(b'antigravity_2').hexdigest()
    profile = Path.home() / '.t3/userdata/providers/antigravity' / profile_id
    if not (profile / 'antigravity-acp').is_dir():
        raise ValueError('请先在 T3 登录 Antigravity02')
    env = {**os.environ, 'GEMINI_HOME': str(profile), 'AGY_CLI_FORCE_FILE_TOKEN_STORAGE': '1',
           'AGY_CLI_DISABLE_AUTO_UPDATE': 'true'}
    with TemporaryDirectory(dir=tmp_dir, prefix='agy-usage-') as work:
        log = Path(work) / 'usage.log'
        result = subprocess.run([
            str(Path.home() / '.local/bin/agy'), '--gemini_dir', str(profile),
            '--app_data_dir', 'antigravity-acp', '--log-file', str(log), 'usage', '--json',
        ], env=env, capture_output=True, timeout=25, check=False)
        if result.returncode:
            raise ValueError('官方 agy 查询失败，请检查副号登录状态或网络')
        # Bind this exact query to its authenticated identity before saving its quota.
        messages = log.read_text(errors='replace')
        emails = {email.lower() for email in re.findall(r'applyAuthResult: email=([^,\s]+)', messages)}
        if emails != {account} or 'because AGY_CLI_FORCE_FILE_TOKEN_STORAGE is set' not in messages:
            raise ValueError('未确认副号身份或登录隔离，请核对 Antigravity02 的 Google 账号')
        body = json.loads(result.stdout)
        command = body.get('command') or {}
        if body.get('status') != 'SUCCESS' or command.get('name') != 'usage':
            raise ValueError('官方 agy 未返回有效额度')
        quota = {}
        for group in command['data']['groups']:
            for bucket in group['buckets']:
                fraction = bucket['remaining_fraction']
                if not is_finite_number(fraction) or not 0 <= fraction <= 1:
                    raise ValueError('官方额度数据异常')
                quota[bucket['id']] = {'remaining_fraction': fraction, 'reset_time': bucket.get('reset_time')}
        if not quota:
            raise ValueError('官方用量查询返回空额度')
        return quota


def secondary_antigravity_quota(provider, primary_path, *, refresh=False, automatic=False):
    directory = Path(primary_path).parent
    path = directory / 'antigravity02_quota.json'
    account = provider['account']
    owner = hashlib.sha256(account.encode()).hexdigest()
    with _secondary_ag_lock:
        status, saved = fetch_antigravity(path, owner=owner)
        if not refresh:
            return status, saved
        threshold = ANTIGRAVITY_SNAPSHOT_TTL if automatic else ANTIGRAVITY_REFRESH_COOLDOWN
        if saved.get('available') and saved['ageSec'] < threshold:
            return status, dict(saved, throttled=True, cooldownRemainingSec=threshold - saved['ageSec'])
        if automatic and _secondary_ag_retry.get(owner, 0) > time.monotonic():
            return status, dict(saved, refreshError='副号额度查询稍后重试')
        try:
            quota = _query_secondary_usage(account, directory.parent / 'tmp')
            raw = {'owner': owner, 'source': 'antigravity-cli-usage', 'updatedAt': time.time_ns() // 1_000_000,
                   'quota': quota}
            with NamedTemporaryFile('w', dir=directory, delete=False) as tmp:
                try:
                    json.dump(raw, tmp)
                    tmp.flush()
                    os.replace(tmp.name, path)
                finally:
                    Path(tmp.name).unlink(missing_ok=True)
        except (ValueError, TypeError, KeyError, AttributeError, OSError, subprocess.TimeoutExpired) as exc:
            _secondary_ag_retry[owner] = time.monotonic() + ANTIGRAVITY_REFRESH_COOLDOWN
            reason = str(exc) if type(exc) is ValueError else '副号查询或保存失败，请检查官方 CLI 和数据目录'
            return status, dict(saved, refreshError=reason)
        _secondary_ag_retry.pop(owner, None)
        status, payload = fetch_antigravity(path, owner=owner)
        return status, dict(payload, refreshed=True, snapshotUpdated=True)


def fetch_generic_quota(api_url, api_key, provider_id, cache=_DEFAULT_CACHE, *, force=False):
    def _fetch():
        headers = {'Authorization': 'Bearer ' + api_key}
        if 'kimi.com/coding' in api_url:
            headers['User-Agent'] = 'KimiCLI/1.6'
        req = urllib.request.Request(api_url, headers=headers)
        if any(host in api_url for host in ('z.ai', 'deepseek', 'moonshot', 'kimi.com')):
            with _PROXY_OPENER.open(req, timeout=10) as resp:
                return json.loads(resp.read())
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read())

    return cache.get_or_fetch(provider_id, _fetch, timeout_label='上游API', force=force)


def fetch_colab(
    provider_id='google_colab',
    colab_bin=None,
    cache=_DEFAULT_CACHE,
    *,
    auth_mode=None,
    adc_path=None,
    force=False,
):
    """Query Google Colab compute-unit balance, rate, active instances, and bound account via official CLI."""
    bin_path = colab_bin or shutil.which('colab') or os.path.expanduser('~/.local/bin/colab')

    def _fetch():
        if not bin_path or not os.path.isfile(bin_path):
            raise FileNotFoundError('未找到 colab CLI 可执行文件')
        env = dict(os.environ)
        base_cmd = [bin_path]
        if auth_mode == 'adc':
            if not adc_path or not os.path.isfile(adc_path):
                raise FileNotFoundError('未找到 Colab ADC 凭证文件')
            env['GOOGLE_APPLICATION_CREDENTIALS'] = adc_path
            base_cmd.append('--auth=adc')
        usage_res = subprocess.run(
            [*base_cmd, 'usage'],
            capture_output=True,
            text=True,
            env=env,
            timeout=15,
            check=False,
        )
        usage_out = (usage_res.stdout or '') + '\n' + (usage_res.stderr or '')
        if usage_res.returncode != 0:
            raise RuntimeError('Colab CLI 查询失败，请检查登录状态或网络')
        bal_m = re.search(r'Current balance:\s*([0-9]+(?:\.[0-9]+)?)\s*compute units', usage_out, re.I)
        if not bal_m:
            raise ValueError('Colab CLI 未返回有效算力余额')
        balance = float(bal_m.group(1))
        if not is_finite_number(balance) or balance < 0:
            raise ValueError('Colab 算力余额数值异常')
        rate_m = re.search(r'Usage rate:\s*([0-9]+(?:\.[0-9]+)?)\s*/\s*hr', usage_out, re.I)
        usage_rate = float(rate_m.group(1)) if rate_m else 0.0
        if not is_finite_number(usage_rate) or usage_rate < 0:
            usage_rate = 0.0
        active_m = re.search(r'Active assignments:\s*(\d+)', usage_out, re.I)
        active_assignments = int(active_m.group(1)) if active_m else 0

        email = ''
        try:
            who_res = subprocess.run(
                [*base_cmd, 'whoami'],
                capture_output=True,
                text=True,
                env=env,
                timeout=10,
                check=False,
            )
            if who_res.returncode == 0:
                em = re.search(r'Email:\s*(\S+@\S+)', who_res.stdout or '', re.I)
                if em:
                    email = em.group(1).strip().lower()
        except Exception:
            email = ''

        return {
            'available': True,
            'email': email,
            'balance': round(balance, 2),
            'usageRate': round(usage_rate, 2),
            'activeAssignments': active_assignments,
        }

    return cache.get_or_fetch(provider_id, _fetch, timeout_label='Google Colab CLI', force=force)


def fetch_runpod(api_key, provider_id, cache=_DEFAULT_CACHE, *, force=False):
    def _fetch():
        gql_req = urllib.request.Request(
            'https://api.runpod.io/graphql?api_key=' + quote(api_key),
            data=json.dumps({'query': '{ myself { clientBalance } }'}).encode('utf-8'),
            headers={'Content-Type': 'application/json'},
            method='POST',
        )
        with _PROXY_OPENER.open(gql_req, timeout=10) as resp:
            balance = json.loads(resp.read())['data']['myself']['clientBalance']

        pods_req = urllib.request.Request(
            'https://api.runpod.io/v2/pods',
            headers={'Authorization': 'Bearer ' + api_key},
        )
        with _PROXY_OPENER.open(pods_req, timeout=10) as resp:
            pods = json.loads(resp.read()).get('pods', [])

        visible_pods = [x for x in pods if (x.get('status') or '').strip().upper() != 'TERMINATED']
        running_count = sum(1 for pd in visible_pods if (pd.get('status') or '').strip().upper() == 'RUNNING')
        pod_list = []
        for pd in visible_pods[:6]:
            gpu = pd.get('gpu') or {}
            gpu_str = (gpu.get('id') or '') + ('×' + str(gpu['count']) if (gpu.get('count') or 1) > 1 else '')
            pod_list.append({
                'name': pd.get('name') or pd.get('id'),
                'status': pd.get('status'),
                'gpu': gpu_str,
                'costPerHr': pd.get('cost'),
                'startedAt': pd.get('startedAt'),
            })
        return {
            'balance': balance,
            'podCount': len(visible_pods),
            'runningCount': running_count,
            'pods': pod_list,
        }

    return cache.get_or_fetch(provider_id, _fetch, timeout_label='RunPod API', force=force)


def fetch_tikhub(api_key, provider_id, cache=_DEFAULT_CACHE, *, force=False):
    def _fetch():
        from curl_cffi import requests as cffi_requests

        r = cffi_requests.get(
            'https://api.tikhub.io/api/v1/tikhub/user/get_user_info',
            headers={'Authorization': 'Bearer ' + api_key},
            impersonate='chrome',
            timeout=10,
        )
        if r.status_code != 200:
            raise ValueError('TikHub API HTTP %d' % r.status_code)
        d = r.json()
        if (d or {}).get('code') != 200:
            raise ValueError('TikHub业务码异常: %r' % (d or {}).get('code'))
        u = (d or {}).get('user_data') or {}
        balance = u.get('balance')
        free_credit = u.get('free_credit')
        if not is_finite_number(balance):
            raise ValueError('balance字段缺失或非数值: %r' % (balance,))
        active = bool(u.get('is_active')) and not bool(u.get('account_disabled'))
        return {
            'balance': float(balance),
            'freeCredit': float(free_credit) if is_finite_number(free_credit) else 0.0,
            'active': active,
        }

    return cache.get_or_fetch(provider_id, _fetch, timeout_label='TikHub API', force=force)


def fetch_neurospark(api_key, provider_id, cache=_DEFAULT_CACHE, *, force=False):
    def _fetch():
        from curl_cffi import requests as cffi_requests

        r = cffi_requests.get(
            'https://api.neuro-spark.ai/v1/usage',
            headers={'Authorization': 'Bearer ' + api_key},
            impersonate='chrome',
            timeout=10,
        )
        if r.status_code != 200:
            raise ValueError('NeuroSpark API HTTP %d' % r.status_code)
        d = r.json()
        if not isinstance(d, dict) or 'total_spend' not in d:
            raise ValueError('NeuroSpark响应结构异常: 缺total_spend')

        def _strict(val, name):
            if not is_finite_number(val) or val < 0:
                raise ValueError('NeuroSpark字段%s非法: %r' % (name, val))
            return float(val)

        used = [
            x for x in (d.get('rows') or [])
            if isinstance(x, dict)
            and is_finite_number(x.get('spend'))
            and float(x['spend']) > 0
        ]
        used.sort(key=lambda x: -float(x['spend']))

        def _row_calls(val):
            return int(val) if is_finite_number(val) and val >= 0 else 0

        return {
            'totalSpend': _strict(d.get('total_spend'), 'total_spend'),
            'todaySpend': _strict(d.get('today_spend'), 'today_spend'),
            'totalCalls': int(_strict(d.get('total_calls'), 'total_calls')),
            'todayCalls': int(_strict(d.get('today_calls'), 'today_calls')),
            'topModels': [
                {
                    'model': str(x.get('model') or '?')[:40],
                    'spend': float(x['spend']),
                    'calls': _row_calls(x.get('calls')),
                }
                for x in used[:3]
            ],
        }

    return cache.get_or_fetch(provider_id, _fetch, timeout_label='NeuroSpark API', force=force)


def fetch_codex(provider_id, codex_auth_path=None, cache=_DEFAULT_CACHE, *, force=False):
    codex_auth_path = codex_auth_path or os.path.expanduser('~/.codex/auth.json')

    def _fetch():
        with open(codex_auth_path, encoding='utf-8') as f:
            auth = json.load(f)['tokens']
        tok = auth.get('access_token') or ''
        acct = auth.get('account_id') or ''
        if not tok:
            raise RuntimeError('auth.json无access_token')
        req = urllib.request.Request(
            'https://chatgpt.com/backend-api/codex/usage',
            headers={
                'Authorization': 'Bearer ' + tok,
                'chatgpt-account-id': acct,
                'User-Agent': 'codex-cli/0.166.0',
            },
        )
        with _PROXY_OPENER.open(req, timeout=10) as resp:
            raw = json.loads(resp.read())
        rl = raw.get('rate_limit') or {}
        pw = rl.get('primary_window') or {}
        sw = rl.get('secondary_window')
        if not codex_valid_pct(pw.get('used_percent')):
            raise ValueError('codex used_percent非法: %r' % (pw.get('used_percent'),))
        return {
            'plan': raw.get('plan_type') or 'unknown',
            'allowed': rl.get('allowed'),
            'primaryWindow': {
                'usedPercent': pw.get('used_percent'),
                'limitWindowSeconds': pw.get('limit_window_seconds'),
                'resetAfterSeconds': pw.get('reset_after_seconds'),
                'resetAt': pw.get('reset_at'),
            } if pw else None,
            'secondaryWindow': {
                'usedPercent': sw.get('used_percent'),
                'limitWindowSeconds': sw.get('limit_window_seconds'),
                'resetAfterSeconds': sw.get('reset_after_seconds'),
                'resetAt': sw.get('reset_at'),
            } if sw and codex_valid_pct(sw.get('used_percent')) else None,
            'hasCredits': (raw.get('credits') or {}).get('has_credits'),
        }

    return cache.get_or_fetch(provider_id, _fetch, timeout_label='Codex API', force=force)


def _b64u_encode(raw_bytes):
    return base64.urlsafe_b64encode(raw_bytes).rstrip(b'=').decode('ascii')


def _mint_gcp_access_token(sa_info, opener=_PROXY_OPENER, now_fn=time.time):
    """Mint and cache a read-only OAuth2 access token from a GCP service account JSON."""
    client_email = sa_info.get('client_email') or ''
    private_key = sa_info.get('private_key') or ''
    token_uri = sa_info.get('token_uri') or 'https://oauth2.googleapis.com/token'
    cache_key = f'{client_email}|{token_uri}'
    now = int(now_fn())
    with _gcp_token_lock:
        cached = _gcp_token_cache.get(cache_key)
        if cached and cached[1] - now > 300:
            return cached[0]

    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    header_b64 = _b64u_encode(json.dumps({'alg': 'RS256', 'typ': 'JWT'}).encode('utf-8'))
    claim_b64 = _b64u_encode(json.dumps({
        'iss': client_email,
        'scope': 'https://www.googleapis.com/auth/bigquery.readonly',
        'aud': token_uri,
        'iat': now,
        'exp': now + 3600,
    }).encode('utf-8'))
    signing_input = f'{header_b64}.{claim_b64}'.encode('ascii')
    key_obj = serialization.load_pem_private_key(private_key.encode('utf-8'), password=None)
    signature = key_obj.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    assertion = f'{header_b64}.{claim_b64}.{_b64u_encode(signature)}'

    req = urllib.request.Request(
        token_uri,
        data=urlencode({
            'grant_type': 'urn:ietf:params:oauth:grant-type:jwt-bearer',
            'assertion': assertion,
        }).encode('utf-8'),
        headers={'Content-Type': 'application/x-www-form-urlencoded'},
        method='POST',
    )
    with opener.open(req, timeout=15) as resp:
        tok = json.loads(resp.read())
    access_token = tok.get('access_token')
    if not access_token:
        raise RuntimeError('GCP OAuth token响应缺少 access_token')
    expires_in = int(tok.get('expires_in') or 3600)
    with _gcp_token_lock:
        _gcp_token_cache[cache_key] = (access_token, now + expires_in)
    return access_token


def _bq_request(url, access_token, body=None, opener=_PROXY_OPENER, timeout=15):
    """Send an authenticated read-only JSON request to the BigQuery REST API."""
    headers = {'Authorization': 'Bearer ' + access_token}
    data = None
    method = 'GET'
    if body is not None:
        headers['Content-Type'] = 'application/json'
        data = json.dumps(body).encode('utf-8')
        method = 'POST'
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with opener.open(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def _clean_billing_amount(value):
    rounded = round(value, 4)
    return 0.0 if abs(rounded) < 1e-4 else rounded


def fetch_gcp_billing(
    sa_path,
    provider_id='google_billing',
    dataset=GCP_BILLING_DEFAULT_DATASET,
    cache=_GCP_BILLING_CACHE,
    opener=_PROXY_OPENER,
    now_fn=time.time,
    *,
    project_id=None,
    force=False,
):
    """Query current-month spend and promotional credit usage from BigQuery Billing Export."""
    if not _SAFE_BQ_IDENT_RE.match(str(dataset or '')):
        return 502, {'error': f'非法 BigQuery 数据集名: {dataset!r}', 'cached': False}
    if not sa_path or not os.path.isfile(sa_path):
        return 502, {'error': '未找到 GCP 只读服务账号密钥文件', 'cached': False}

    def _fetch():
        with open(sa_path, encoding='utf-8') as f:
            sa_info = json.load(f)
        proj = str(project_id or sa_info.get('project_id') or '').strip()
        if not _SAFE_GCP_PROJECT_RE.match(proj) or not sa_info.get('client_email') or not sa_info.get('private_key'):
            raise ValueError('GCP 服务账号 JSON 字段不完整或 project_id 非法')

        token = _mint_gcp_access_token(sa_info, opener=opener, now_fn=now_fn)
        ds_url = f'https://bigquery.googleapis.com/bigquery/v2/projects/{quote(proj)}/datasets/{quote(dataset)}'
        ds_meta = _bq_request(ds_url, token, opener=opener)
        location = str(ds_meta.get('location') or 'US')

        tb_url = f'{ds_url}/tables?maxResults=50'
        tb_resp = _bq_request(tb_url, token, opener=opener)
        export_tables = sorted(
            [
                str((t.get('tableReference') or {}).get('tableId') or '')
                for t in (tb_resp.get('tables') or [])
                if re.match(r'^gcp_billing_export_v1_[A-Za-z0-9_]+$', str((t.get('tableReference') or {}).get('tableId') or ''))
            ],
            reverse=True,
        )
        if not export_tables:
            return {
                'available': False,
                'reason': 'waiting_first_export',
                'projectId': proj,
                'dataset': dataset,
                'location': location,
                'hint': '已连通 · 首份账单生成中（2~24h）',
            }

        table_id = export_tables[0]
        sql = (
            "SELECT "
            "ANY_VALUE(currency) AS currency, "
            "ROUND(SUM(IF(service.description = 'Gemini API' AND cost_type = 'regular', cost, 0)), 4) AS api_gross, "
            "ROUND(SUM(IF(service.description = 'Gemini API' AND cost_type = 'regular', IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0), 0)), 4) AS api_credits, "
            "ROUND(SUM(IF(service.description = 'Gemini API' AND cost_type = 'regular', IFNULL((SELECT SUM(IF(c.type = 'PROMOTION', c.amount, 0)) FROM UNNEST(credits) c), 0), 0)), 4) AS api_promo_credits, "
            "ROUND(SUM(IF(service.description = 'Gemini API' AND cost_type = 'regular', IFNULL((SELECT SUM(IF(c.type = 'DISCOUNT', c.amount, 0)) FROM UNNEST(credits) c), 0), 0)), 4) AS api_discount_credits, "
            "ROUND(SUM(IF(service.description = 'Gemini API' AND cost_type = 'regular', cost + IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0), 0)), 4) AS api_net, "
            "ROUND(SUM(IF(service.description = 'Gemini API' AND cost_type = 'regular' AND DATE(usage_start_time, 'Asia/Shanghai') = CURRENT_DATE('Asia/Shanghai'), cost, 0)), 4) AS today_api_gross, "
            "ROUND(SUM(IF(cost_type = 'adjustment', cost + IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0), 0)), 4) AS adjustment_cost, "
            "ROUND(SUM(IF(cost_type = 'tax', cost + IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0), 0)), 4) AS tax_cost, "
            "COUNT(*) AS row_count, "
            "MAX(CAST(export_time AS STRING)) AS last_export_time, "
            "MAX(invoice.month) AS invoice_month "
            f"FROM `{proj}.{dataset}.{table_id}` "
            "WHERE invoice.month = FORMAT_DATE('%Y%m', CURRENT_DATE('Asia/Shanghai'))"
        )
        q_url = f'https://bigquery.googleapis.com/bigquery/v2/projects/{quote(proj)}/queries'
        q_resp = _bq_request(
            q_url,
            token,
            body={'query': sql, 'useLegacySql': False, 'location': location},
            opener=opener,
        )
        if q_resp.get('jobComplete') is False:
            raise RuntimeError('BigQuery 查询超时未完成')

        rows = q_resp.get('rows') or []
        vals = (rows[0].get('f') or []) if rows and isinstance(rows[0], dict) else []

        def _cell(idx):
            if idx < len(vals) and isinstance(vals[idx], dict):
                return vals[idx].get('v')
            return None

        def _float_cell(idx):
            raw_v = _cell(idx)
            try:
                val = float(raw_v) if raw_v is not None else 0.0
                return val if math.isfinite(val) else 0.0
            except (TypeError, ValueError):
                return 0.0

        currency = str(_cell(0) or 'USD').upper()
        api_gross = _clean_billing_amount(_float_cell(1))
        api_credits = _clean_billing_amount(max(0.0, -_float_cell(2)))
        api_promo_credits = _clean_billing_amount(max(0.0, -_float_cell(3)))
        api_discount_credits = _clean_billing_amount(max(0.0, -_float_cell(4)))
        api_net = _clean_billing_amount(_float_cell(5))
        today_api_gross = _clean_billing_amount(_float_cell(6))
        bill_adjustment = _clean_billing_amount(_float_cell(7))
        bill_tax = _clean_billing_amount(_float_cell(8))
        try:
            row_count = int(_cell(9) or 0)
        except (TypeError, ValueError):
            row_count = 0
        last_export_time = _cell(10)
        raw_month = str(_cell(11) or '').strip()
        if re.match(r'^\d{6}$', raw_month):
            invoice_month = f'{raw_month[:4]}-{raw_month[4:6]}'
        else:
            tz_sh = datetime.timezone(datetime.timedelta(hours=8))
            invoice_month = datetime.datetime.fromtimestamp(now_fn(), tz_sh).strftime('%Y-%m')

        return {
            'available': True,
            'projectId': proj,
            'dataset': dataset,
            'tableId': table_id,
            'location': location,
            'invoiceMonth': invoice_month,
            'currency': currency,
            'apiGross': api_gross,
            'apiCredits': api_credits,
            'apiPromoCredits': api_promo_credits,
            'apiDiscountCredits': api_discount_credits,
            'apiNet': api_net,
            'todayApiGross': today_api_gross,
            'billAdjustment': bill_adjustment,
            'billTax': bill_tax,
            'monthGross': api_gross,
            'monthCredits': api_credits,
            'monthNet': api_net,
            'todayGross': today_api_gross,
            'rowCount': row_count,
            'lastExportTime': str(last_export_time) if last_export_time else None,
        }

    return cache.get_or_fetch(provider_id, _fetch, timeout_label='Google BigQuery API', force=force)


def _to_finite_float(value, default=0.0):
    try:
        num = float(value) if value is not None else default
        return num if math.isfinite(num) else default
    except (TypeError, ValueError):
        return default


def _tencent_tc3_request(
    action,
    payload_dict,
    secret_id,
    secret_key,
    version='2018-07-09',
    opener=_DIRECT_OPENER,
    now_fn=time.time,
):
    """Send a TC3-HMAC-SHA256 signed POST request to billing.tencentcloudapi.com."""
    host = 'billing.tencentcloudapi.com'
    service = 'billing'
    payload = json.dumps(payload_dict, separators=(',', ':'))
    ts = int(now_fn())
    date = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime('%Y-%m-%d')

    ct = 'application/json; charset=utf-8'
    canonical_headers = f'content-type:{ct}\nhost:{host}\nx-tc-action:{action.lower()}\n'
    signed_headers = 'content-type;host;x-tc-action'
    hashed_payload = hashlib.sha256(payload.encode('utf-8')).hexdigest()
    canonical_req = f'POST\n/\n\n{canonical_headers}\n{signed_headers}\n{hashed_payload}'
    cred_scope = f'{date}/{service}/tc3_request'
    str_to_sign = f'TC3-HMAC-SHA256\n{ts}\n{cred_scope}\n{hashlib.sha256(canonical_req.encode("utf-8")).hexdigest()}'

    def _sign(key_bytes, msg):
        return hmac.new(key_bytes, msg.encode('utf-8'), hashlib.sha256).digest()

    k_date = _sign(('TC3' + secret_key).encode('utf-8'), date)
    k_service = _sign(k_date, service)
    k_signing = _sign(k_service, 'tc3_request')
    sig = hmac.new(k_signing, str_to_sign.encode('utf-8'), hashlib.sha256).hexdigest()
    auth = f'TC3-HMAC-SHA256 Credential={secret_id}/{cred_scope}, SignedHeaders={signed_headers}, Signature={sig}'

    req = urllib.request.Request(
        f'https://{host}',
        data=payload.encode('utf-8'),
        headers={
            'Authorization': auth,
            'Content-Type': ct,
            'Host': host,
            'X-TC-Action': action,
            'X-TC-Timestamp': str(ts),
            'X-TC-Version': version,
        },
        method='POST',
    )
    with opener.open(req, timeout=15) as resp:
        data = json.loads(resp.read())
    return (data.get('Response') if isinstance(data, dict) else {}) or {}


def fetch_tencent_billing(
    secret_id,
    secret_key,
    provider_id='tencent_billing',
    cache=_TENCENT_BILLING_CACHE,
    opener=_DIRECT_OPENER,
    now_fn=time.time,
    *,
    force=False,
):
    """Query Tencent Cloud read-only account balance and current-month billing/cost summary."""
    if not secret_id or not secret_key:
        return 502, {'error': '未配置腾讯云只读凭证', 'cached': False}

    def _fetch():
        tz_sh = datetime.timezone(datetime.timedelta(hours=8))
        now_dt = datetime.datetime.fromtimestamp(now_fn(), tz_sh)
        month = now_dt.strftime('%Y-%m')
        begin_date = now_dt.strftime('%Y-%m-01')
        end_date = now_dt.strftime('%Y-%m-%d')

        bill_resp = _tencent_tc3_request(
            'DescribeBillSummaryByProduct',
            {'BeginTime': month, 'EndTime': month},
            secret_id,
            secret_key,
            opener=opener,
            now_fn=now_fn,
        )
        if 'Error' in bill_resp:
            err = bill_resp['Error'] or {}
            raise RuntimeError(f"腾讯云账单接口错误: {err.get('Code', '')} {err.get('Message', '')}".strip())

        bill_total = bill_resp.get('SummaryTotal') or {}
        month_real_bill = round(_to_finite_float(bill_total.get('RealTotalCost')), 2)
        month_cash_bill = round(_to_finite_float(bill_total.get('CashPayAmount')), 2)
        month_voucher_bill = round(_to_finite_float(bill_total.get('VoucherPayAmount')), 2)

        cost_resp = _tencent_tc3_request(
            'DescribeCostSummaryByProduct',
            {'BeginTime': begin_date, 'EndTime': end_date, 'Limit': 20, 'Offset': 0},
            secret_id,
            secret_key,
            opener=opener,
            now_fn=now_fn,
        )
        if 'Error' in cost_resp:
            err = cost_resp['Error'] or {}
            raise RuntimeError(f"腾讯云成本接口错误: {err.get('Code', '')} {err.get('Message', '')}".strip())

        cost_total = cost_resp.get('Total') or {}
        month_cost = round(_to_finite_float(cost_total.get('RealTotalCost')), 2)
        products = []
        for item in (cost_resp.get('Data') or []):
            if not isinstance(item, dict):
                continue
            cval = round(_to_finite_float(item.get('RealTotalCost')), 2)
            if cval <= 0:
                continue
            pname = str(item.get('BusinessCodeName') or item.get('BusinessCode') or '').strip()[:30]
            if pname:
                products.append({'name': pname, 'cost': cval})
        products.sort(key=lambda x: -x['cost'])
        products = products[:3]

        balance_ok = False
        balance_cny = None
        freeze_cny = 0.0
        owe_cny = 0.0
        try:
            bal_resp = _tencent_tc3_request(
                'DescribeAccountBalance',
                {},
                secret_id,
                secret_key,
                opener=opener,
                now_fn=now_fn,
            )
            if 'Error' not in bal_resp:
                raw_bal = bal_resp.get('RealBalance')
                if not is_finite_number(raw_bal):
                    raw_bal = bal_resp.get('CashAccountBalance')
                if not is_finite_number(raw_bal):
                    raw_bal = bal_resp.get('Balance')
                if is_finite_number(raw_bal):
                    balance_ok = True
                    balance_cny = round(float(raw_bal) / 100.0, 2)
                    freeze_cny = round(_to_finite_float(bal_resp.get('FreezeAmount')) / 100.0, 2)
                    owe_cny = round(_to_finite_float(bal_resp.get('OweAmount')) / 100.0, 2)
        except Exception:
            balance_ok = False

        return {
            'available': True,
            'month': month,
            'balanceAvailable': balance_ok,
            'balanceCny': balance_cny,
            'freezeCny': freeze_cny,
            'oweCny': owe_cny,
            'monthRealBill': month_real_bill,
            'monthCashBill': month_cash_bill,
            'monthVoucherBill': month_voucher_bill,
            'monthCost': month_cost,
            'products': products,
        }

    return cache.get_or_fetch(provider_id, _fetch, timeout_label='腾讯云计费 API', force=force)


def _manual_snapshot(provider, directory, force, fetch_live):
    pid = provider['id']
    path = Path(directory) / f'{pid}_quota.json'
    # Keep the owner and filename compatible with existing Google Flow snapshots.
    sa_ident = ''
    if provider.get('saPath'):
        sa_ident = provider['saPath'] + ':' + provider.get('dataset', '')
        if provider.get('projectId'):
            sa_ident += ':' + provider['projectId']
    identity = (provider.get('account', '').strip().lower() or provider.get('secretId')
                or sa_ident
                or provider.get('apiKey', ''))
    owner = hashlib.sha256(identity.encode()).hexdigest()

    def read_saved():
        try:
            saved = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}
        if not isinstance(saved, dict) or saved.pop('owner', None) != owner:
            return {}
        if pid == 'google_flow' and 'quotaFetchedAt' in saved:
            if type(saved.get('credits')) is not int or saved['credits'] < 0:
                return {}
        return saved

    if not force:
        return 200, read_saved() or {'noSnapshot': True}

    with _manual_locks[pid]:
        saved = read_saved()
        recent = _manual_last_attempt.get((path, owner), 0)
        if saved and time.monotonic() - recent < 3:
            return 200, saved
        try:
            code, data = fetch_live(owner)
            if code != 200 or data.get('error') or data.get('cached'):
                raise ValueError(data.get('refreshError') or data.get('error') or '供应商暂不可用')
        except (ValueError, OSError) as exc:
            data = dict(saved or {'noSnapshot': True}, refreshError='刷新失败 · ' + str(exc))
        try:
            with NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as tmp:
                try:
                    json.dump(dict(data, owner=owner), tmp)
                    tmp.flush()
                    os.replace(tmp.name, path)
                finally:
                    Path(tmp.name).unlink(missing_ok=True)
        except OSError:
            return 502, {'error': '无法保存额度读数，请检查数据目录'}
        _manual_last_attempt[(path, owner)] = time.monotonic()
        return 200, data


def fetch_quota(provider, antigravity_snapshot_path, codex_auth_path=None, cache=_DEFAULT_CACHE, *, force=False):
    if provider['id'] in MANUAL_QUOTA_IDS:
        return _manual_snapshot(provider, os.path.dirname(antigravity_snapshot_path), force,
                                lambda owner: _fetch_live_quota(provider, antigravity_snapshot_path, codex_auth_path,
                                                                cache, force=True, cache_key=owner))
    return _fetch_live_quota(provider, antigravity_snapshot_path, codex_auth_path, cache, force=force)


def _fetch_live_quota(provider, antigravity_snapshot_path, codex_auth_path, cache, *, force, cache_key=None):
    """Dispatch quota query by provider quotaType."""
    qtype = provider.get('quotaType')
    pid = provider['id'] if cache_key is None else provider['id'] + ':' + cache_key
    if provider['id'] == 'antigravity02':
        return secondary_antigravity_quota(provider, antigravity_snapshot_path)
    if qtype == 'antigravity_quota':
        return fetch_antigravity(antigravity_snapshot_path)
    if qtype == 'google_flow_credits':
        credits, stamp = read_flow_credits(provider['account'].strip().lower())
        return 200, {'credits': credits, 'quotaFetchedAt': stamp}
    if qtype == 'gcp_billing':
        return fetch_gcp_billing(
            provider['saPath'],
            provider_id=pid,
            force=force,
            dataset=provider.get('dataset') or GCP_BILLING_DEFAULT_DATASET,
            project_id=provider.get('projectId'),
        )
    if qtype == 'tencent_billing':
        return fetch_tencent_billing(
            provider['secretId'],
            provider['secretKey'],
            provider_id=pid,
            force=force,
        )
    if qtype == 'colab_usage':
        return fetch_colab(
            pid,
            colab_bin=provider.get('colabBin'),
            auth_mode=provider.get('colabAuth'),
            adc_path=provider.get('adcPath'),
            cache=cache,
            force=force,
        )
    if qtype == 'runpod_gpu':
        return fetch_runpod(provider['apiKey'], pid, cache=cache, force=force)
    if qtype == 'tikhub_balance':
        return fetch_tikhub(provider['apiKey'], pid, cache=cache, force=force)
    if qtype == 'neurospark_usage':
        return fetch_neurospark(provider['apiKey'], pid, cache=cache, force=force)
    if qtype == 'codex_usage':
        return fetch_codex(pid, codex_auth_path=codex_auth_path, cache=cache, force=force)
    return fetch_generic_quota(provider['quotaApi'], provider['apiKey'], pid, cache=cache, force=force)
