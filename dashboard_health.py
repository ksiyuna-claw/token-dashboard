"""Local macOS health measurements for the dashboard."""
import os
import re
import shutil
import subprocess
import time
import urllib.request
import json


def parse_swap_usage(output):
    pattern = r"(\d+(?:\.\d+)?)\s*([BKMGTP])(?:i?B)?"
    match = re.search(r"total\s*=\s*" + pattern + r"\s+used\s*=\s*" + pattern + r"(?=\s|$)", output, re.I)
    if not match:
        return {}
    factors = {"B": 1 / 1024**2, "K": 1 / 1024, "M": 1, "G": 1024, "T": 1024**2, "P": 1024**3}
    total = float(match[1]) * factors[match[2].upper()]
    used = float(match[3]) * factors[match[4].upper()]
    return {"swap_total_m": round(total, 2), "swap_used_m": round(used, 2),
            "swap_pct": round(100 * used / total, 1) if total else 0}


def collect_system_health():
    """获取系统健康指标（CPU、内存、CDP Chrome）"""
    result = {'ts': time.time()}
    try:
        # CPU 使用率 + CDP Chrome 重页面检测（合并为单次 ps 调用）
        r = subprocess.run(['/bin/ps', '-A', '-o', 'pid=,%cpu=,rss=,command='], capture_output=True, text=True, timeout=5)
        total_cpu = 0.0
        cdp_renderers = []
        for line in r.stdout.splitlines():
            parts = line.strip().split(None, 3)
            if len(parts) < 3:
                continue
            try:
                cpu = float(parts[1])
                total_cpu += cpu
                cmd = parts[3] if len(parts) > 3 else ''
                if 'chrome-debug' in cmd and 'renderer' in cmd and cpu > 10:
                    cdp_renderers.append({'pid': parts[0], 'cpu': round(cpu, 1), 'rss_mb': round(int(parts[2]) / 1024, 1)})
            except ValueError:
                continue
        ncpu = os.cpu_count() or 1
        result['cpu_pct'] = round(total_cpu / ncpu, 1)
        result['cpu_cores'] = ncpu

        # 内存使用率
        r = subprocess.run(['/usr/bin/vm_stat'], capture_output=True, text=True, timeout=5)
        mem = {}
        for line in r.stdout.strip().split('\n'):
            if ':' in line:
                k, v = line.split(':', 1)
                try:
                    mem[k.strip()] = int(v.strip().rstrip('.').replace('.', ''))
                except ValueError:
                    pass
        page_size = 16384  # ARM64 macOS default
        used = mem.get('Pages active', 0) + mem.get('Pages wired down', 0) + mem.get('Pages speculative', 0)
        free = mem.get('Pages free', 0) + mem.get('Pages inactive', 0) + mem.get('Pages purgeable', 0)
        total_mem = (used + free) * page_size
        used_mem = used * page_size
        result['mem_total_gb'] = round(total_mem / (1024**3), 1)
        result['mem_used_gb'] = round(used_mem / (1024**3), 1)
        result['mem_pct'] = round(used_mem / total_mem * 100, 1) if total_mem else 0

        # Swap 用量
        r = subprocess.run(['/usr/sbin/sysctl', 'vm.swapusage'], capture_output=True, text=True, timeout=5)
        if r.returncode == 0:
            result.update(parse_swap_usage(r.stdout))

        if cdp_renderers:
            # 尝试获取页面标题
            try:
                req = urllib.request.Request('http://127.0.0.1:18800/json', method='GET')
                with urllib.request.urlopen(req, timeout=3) as resp:
                    pages = json.loads(resp.read())
                    titles = [p.get('title', '')[:30] for p in pages if p.get('type') == 'page']
                    result['cdp_pages'] = titles[:5]
            except Exception:
                pass
        result['cdp_renderers'] = cdp_renderers
        result['cdp_ok'] = len(cdp_renderers) == 0

        # 磁盘空间（口径说明：已用%=全容器口径shutil.disk_usage，与health_check告警同算法；
        # 旧df /在macOS测只读系统卷(~13G自占用)恒显15-16%误导；标签注明「磁盘已用」防误读为剩余）
        try:
            _du = shutil.disk_usage('/')
            result['disk_total_gb'] = round(_du.total / 1073741824, 1)
            result['disk_used_gb'] = round(_du.used / 1073741824, 1)
            result['disk_pct'] = int(round(_du.used / _du.total * 100))
            result.pop('disk_error', None)  # R1(1110)④二轮：恢复时清掉上次失败的stale错误标记
        except (OSError, ZeroDivisionError) as _de:
            # R1(1110): 显式不可用态替代吞异常——disk_pct=None+disk_error（无堆栈，前端走未知态中性色）
            result['disk_pct'] = None
            result['disk_error'] = 'unavailable: ' + type(_de).__name__

        # 可选外置/数据盘挂载状态（通过环境变量 DASHBOARD_EXTRA_DISK_PATH 配置）
        _zhitai_path = os.environ.get('DASHBOARD_EXTRA_DISK_PATH', '').strip()
        try:
            if _zhitai_path and (os.path.ismount(_zhitai_path) or os.path.isdir(_zhitai_path)):
                _zdu = shutil.disk_usage(_zhitai_path)
                result['zhitai_mounted'] = True
                result['zhitai_total_gb'] = round(_zdu.total / 1073741824, 1)
                result['zhitai_used_gb'] = round(_zdu.used / 1073741824, 1)
                result['zhitai_free_gb'] = round(_zdu.free / 1073741824, 1)
                result['zhitai_pct'] = int(round(_zdu.used / _zdu.total * 100))
                result.pop('zhitai_error', None)
            else:
                result['zhitai_mounted'] = False
                result['zhitai_pct'] = None
        except (OSError, ZeroDivisionError) as _ze:
            result['zhitai_mounted'] = False
            result['zhitai_pct'] = None
            result['zhitai_error'] = 'unavailable: ' + type(_ze).__name__

        # 系统负载
        r = subprocess.run(['/usr/bin/uptime'], capture_output=True, text=True, timeout=5)
        m = re.search(r'load averages?: ([\d.]+)\s+([\d.]+)\s+([\d.]+)', r.stdout)
        if m:
            result['load_1m'] = float(m.group(1))
            result['load_5m'] = float(m.group(2))
            result['load_15m'] = float(m.group(3))

    except Exception as e:
        result['error'] = str(e)

    return result
