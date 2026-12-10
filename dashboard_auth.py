"""Login and signed sessions shared by dashboard request handlers."""
import base64
import hashlib
import hmac
import json
import logging
import threading
import time

# ── Auth 配置（JWT 无状态认证）─────────
import os
_AUTH_ENV_PATH = os.environ.get('DASHBOARD_AUTH_ENV', os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env'))
_AUTH_USER = os.environ.get('DASHBOARD_USER', 'admin')
_AUTH_PASS = ''
_SESSION_MAX_AGE = 30 * 24 * 3600  # 30天（秒）
_JWT_SECRET = None  # JWT签名密钥，延迟初始化
_login_attempts = {}  # ip -> [timestamps] 登录频率限制
_login_attempts_lock = threading.Lock()
_LOGIN_MAX_ATTEMPTS = 5  # 60秒内最多5次
_LOGIN_WINDOW = 60  # 60秒窗口

def _load_auth_password():
    """从环境变量 DASHBOARD_PASSWORD 或本地 .env 读取密码（可选）"""
    global _AUTH_PASS, _JWT_SECRET
    _AUTH_PASS = os.environ.get('DASHBOARD_PASSWORD', '').strip()
    _JWT_SECRET = None
    if _AUTH_PASS or not os.path.isfile(_AUTH_ENV_PATH):
        return
    try:
        with open(_AUTH_ENV_PATH) as f:
            for line in f:
                line = line.strip()
                if line.startswith('DASHBOARD_PASSWORD='):
                    _AUTH_PASS = line.split('=', 1)[1].strip()
                    break
    except Exception as e:
        logging.warning(f'[AUTH] 读取密码失败: {e}')

_load_auth_password()

# ── JWT 无状态认证工具函数 ────────────────────────────
def _get_jwt_secret():
    """延迟初始化JWT密钥，基于认证密码派生"""
    global _JWT_SECRET
    if _JWT_SECRET is None:
        if _AUTH_PASS:
            # R2（issue-0235第2轮）：PBKDF2派生独立JWT密钥，不再用登录密码原文。副作用：密钥变更后现存JWT全部失效，用户需重新登录一次
            _JWT_SECRET = hashlib.pbkdf2_hmac('sha256', _AUTH_PASS.encode('utf-8'), b'token-dashboard-jwt', 100000)
        else:
            raise RuntimeError("Dashboard credentials unavailable")
    return _JWT_SECRET

def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('utf-8')

def _b64url_decode(s: str) -> bytes:
    padding = 4 - len(s) % 4
    if padding != 4:
        s += '=' * padding
    return base64.urlsafe_b64decode(s)

def _jwt_create(user: str, expires_in: int = 30 * 24 * 3600) -> str:
    """生成JWT token"""
    header = _b64url_encode(b'{"alg":"HS256","typ":"JWT"}')
    payload_dict = {'user': user, 'exp': int(time.time()) + expires_in}
    payload = _b64url_encode(json.dumps(payload_dict).encode('utf-8'))
    signing_input = f'{header}.{payload}'.encode('utf-8')
    signature = hmac.new(_get_jwt_secret(), signing_input, hashlib.sha256).digest()
    sig_b64 = _b64url_encode(signature)
    return f'{header}.{payload}.{sig_b64}'

def _jwt_verify(token: str) -> bool:
    """验证JWT token：签名正确 + 未过期。返回True表示有效。"""
    if not token or token.count('.') != 2:
        return False
    try:
        header, payload, sig = token.split('.')
        signing_input = f'{header}.{payload}'.encode('utf-8')
        expected_sig = hmac.new(_get_jwt_secret(), signing_input, hashlib.sha256).digest()
        provided_sig = _b64url_decode(sig)
        if not hmac.compare_digest(expected_sig, provided_sig):
            return False
        payload_dict = json.loads(_b64url_decode(payload))
        if payload_dict.get('exp', 0) <= time.time():
            return False
        return True
    except Exception:
        return False

def _check_login_rate_limit(client_ip):
    """检查登录频率，返回True表示允许尝试"""
    now = time.time()
    with _login_attempts_lock:
        attempts = _login_attempts.get(client_ip, [])
        # 清理60秒外的记录
        attempts = [t for t in attempts if now - t < _LOGIN_WINDOW]
        if len(attempts) >= _LOGIN_MAX_ATTEMPTS:
            _login_attempts[client_ip] = attempts
            return False
        attempts.append(now)
        _login_attempts[client_ip] = attempts
        return True

def _create_session(user):
    """创建JWT token（无状态，服务器不需要存储）"""
    return _jwt_create(user, _SESSION_MAX_AGE)

def _check_session(handler):
    """检查Cookie中的JWT token，返回True表示已登录"""
    cookie_header = handler.headers.get('Cookie', '')
    if not cookie_header:
        return False
    for part in cookie_header.split(';'):
        part = part.strip()
        if part.startswith('td_session='):
            token = part[len('td_session='):]
            return _jwt_verify(token)
    return False

# Basic Auth 已移除（用户反馈体验差），统一用 Cookie Session Auth

_LOGIN_HTML = '''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>🦐 Token 看板登录</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:-apple-system,'Segoe UI',sans-serif;background:#0d1117;color:#e6edf3;display:flex;justify-content:center;align-items:center;min-height:100vh}
.card{background:#161b22;border:1px solid #30363d;border-radius:12px;padding:32px;width:320px}
.card h1{font-size:20px;margin-bottom:4px}
.card .sub{font-size:13px;color:#8b949e;margin-bottom:24px}
.field{margin-bottom:16px}
.field label{display:block;font-size:13px;color:#8b949e;margin-bottom:6px}
.field input{width:100%;padding:10px 12px;background:#0d1117;border:1px solid #30363d;border-radius:6px;color:#e6edf3;font-size:14px}
.field input:focus{outline:none;border-color:#58a6ff}
.btn{width:100%;padding:10px;background:#238636;border:1px solid #238636;border-radius:6px;color:#fff;font-size:14px;font-weight:600;cursor:pointer}
.btn:hover{background:#2ea043}
.err{color:#f85149;font-size:13px;margin-top:12px;text-align:center}
.remember{margin-bottom:16px}
.remember label{display:flex;align-items:center;gap:6px;font-size:13px;color:#8b949e;cursor:pointer}
.remember input{width:auto}
</style></head>
<body><div class="card">
<h1>🦐 Token 看板</h1>
<div class="sub">请登录</div>
<form method="POST" action="/login">
<div class="field"><label>用户名</label><input type="text" name="username" autofocus></div>
<div class="field"><label>密码</label><input type="password" name="password"></div>
<div class="remember"><label><input type="checkbox" name="remember" value="1" checked> 记住我（30天免登录）</label></div>
<button type="submit" class="btn">登录</button>
</form>
</div></body></html>'''

def _send_login_page(handler):
    """发送登录页面"""
    body = _LOGIN_HTML.encode('utf-8')
    handler.send_response(200)
    handler.send_header('Content-Type', 'text/html; charset=utf-8')
    handler.send_header('Content-Length', len(body))
    handler.end_headers()
    if handler.command != "HEAD":
        handler.wfile.write(body)

def _send_auth_challenge(handler):
    """未登录时跳转到登录页"""
    handler.send_response(302)
    handler.send_header('Location', '/login')
    handler.send_header('Content-Type', 'text/plain')
    handler.end_headers()
