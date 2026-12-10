"""Read Google Flow's account panel in a fresh tab of the signed-in Chrome profile."""
import json
import logging
import os
import re
import shutil
import subprocess
import time

FLOW_URL = 'https://flow.google.com/'
_READ_PANEL = r"""async () => {
  const owner = ACCOUNT_EMAIL;
  let opened = false;
  const deadline = Date.now() + 4800;
  do {
    if (location.origin !== 'https://flow.google.com' || location.pathname !== '/') return {status: 'login'};
    const button = document.querySelector('[aria-label="账号详情"], [aria-label="Account details" i]');
    if (button && !opened) {
      button.click();
      opened = true;
    }
    const panel = document.querySelector('flow-account-panel');
    if (panel?.innerText.includes('@')) {
      if (!panel.innerText.toLowerCase().split(/\s+/).includes(owner)) return {status: 'account'};
      const area = panel.querySelector('[aria-label="点数显示"], [aria-label="Credits display" i]');
      for (const link of area?.querySelectorAll('a') || []) {
        if (/Google Flow (点数|credits)|AI credits/i.test(link.innerText)) return {label: link.innerText.trim()};
      }
    }
    await new Promise(resolve => setTimeout(resolve, 120));
  } while (Date.now() < deadline);
  return {status: opened ? 'unavailable' : 'login'};
}"""
_ERRORS = {
    'account': 'Flow 当前账号与看板配置不符，请切回会员账号',
    'login': '请在本机 Chrome 登录 Flow 会员账号',
    'unavailable': 'Flow 账号页未显示可用点数，请稍后刷新',
}


def _browser(*args, timeout):
    cli = shutil.which('openclaw') or '/opt/homebrew/bin/openclaw'
    # The launch agent may have a shorter PATH than the interactive shell.
    env = dict(os.environ, PATH=os.path.dirname(cli) + os.pathsep + os.environ.get('PATH', ''))
    try:
        result = subprocess.run(
            [cli, 'browser', '--browser-profile', 'chrome', '--json', '--timeout', '9000', *args],
            capture_output=True, text=True, env=env, timeout=timeout, check=True,
        )
        return json.loads(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        raise ValueError('Flow 浏览器连接失败，请检查本机 Chrome 和 OpenClaw 浏览器扩展') from None


def read_flow_credits(account):
    tab = _browser('open', FLOW_URL, timeout=14)
    target = tab.get('targetId')
    if not isinstance(target, str) or not target:
        raise ValueError('未能打开 Flow 查询页')
    try:
        fn = _READ_PANEL.replace('ACCOUNT_EMAIL', json.dumps(account))
        response = _browser('evaluate', '--target-id', target, '--fn', fn, timeout=17)
        panel = response.get('result') or {}
        if not isinstance(panel, dict) or panel.get('status') or response.get('url', '').split('?')[0] != FLOW_URL:
            reason = panel.get('status') if isinstance(panel, dict) else None
            raise ValueError(_ERRORS.get(reason, _ERRORS['unavailable']))
        match = re.fullmatch(r'(\d{1,3}(?:,\d{3})+|\d+)\s*(?:个\s*Google Flow 点数|(?:Google Flow|AI) credits?)',
                             str(panel.get('label', '')), flags=re.I | re.ASCII)
        if not match:
            raise ValueError(_ERRORS['unavailable'])
        return int(match[1].replace(',', '')), time.time_ns() // 1_000_000
    finally:
        try:
            _browser('close', target, timeout=12)
        except ValueError:
            logging.warning('未能关闭本次 Flow 余额查询页')
