# -*- coding: utf-8 -*-
"""
ADS License Manager & Watchdog (v28)
负责 Keysight ADS 许可证服务 (27009 / agileesofd) 的检测与守护：
1. 优先只读检测端口与 Vendor Daemon (agileesofd) 是否处于 UP 状态；
2. 若遇到机器重启或服务未开，自动在后台拉起一次并等待就绪；
3. 若确实遇到严重不可恢复的 License 故障，如实记录并抛出 ADSLicenseError 暂停流水线；
4. 杜绝旧代码因单一残留标记而死锁的逻辑漏洞。
"""
import json
import errno
import os
import socket
import sys
import subprocess
import time
from pathlib import Path

_core_dir = Path(__file__).resolve().parent
_opt_dir = _core_dir.parent
if str(_opt_dir) not in sys.path:
    sys.path.insert(0, str(_opt_dir))

import config

LICENSE_FILE = r"D:\study\scientific research\ADS\license.lic"
LMGRD_DIR = r"D:\study\scientific research\ADS\EEsof_License_Tools\bin\win32_64"
LOG_FILE = r"C:\Users\Public\Wizard_server_log.txt"
FAILURE_PATH = Path(__file__).resolve().parents[1] / "work/v28/ads_license_failure.json"
_checked_at = 0.0

class ADSLicenseError(RuntimeError):
    def __init__(self, message, kind="license"):
        super().__init__(message)
        self.kind = kind

def record_license_failure(message, kind="license"):
    FAILURE_PATH.parent.mkdir(parents=True, exist_ok=True)
    FAILURE_PATH.write_text(
        json.dumps({
            "time": time.strftime('%Y-%m-%d %H:%M:%S'),
            "event_ns": time.time_ns(),
            "kind": kind,
            "license_spec": config.ADS_LICENSE_SPEC,
            "message": message,
            "wizard_log": LOG_FILE
        }, ensure_ascii=False, indent=2),
        encoding="utf8"
    )
    raise ADSLicenseError(f"ADS_{kind.upper()}_FAILURE: {message}; 详见 {FAILURE_PATH}", kind)

def check_solver_license(returncode, stdout="", stderr=""):
    message = stdout + "\n" + stderr
    if returncode == 120 or any(t in message.lower() for t in
            ('license unavailable', 'license is not available', 'licensing error',
             'appropriate license', 'flexlm error', 'license checkout failed')):
        FAILURE_PATH.parent.mkdir(parents=True,exist_ok=True)
        FAILURE_PATH.with_suffix('.log').write_text(message,encoding='utf8')
        record_license_failure(f"hpeesofsim exit={returncode}\n{message[-6000:]}")

def ensure_license(force_check=False):
    global _checked_at
    if not force_check and time.monotonic() - _checked_at < 15:
        return True

    exe = Path(LMGRD_DIR) / "lmutil.exe"
    lmgrd_exe = Path(LMGRD_DIR) / "lmgrd.exe"
    def _query_status():
        try:
            proc = subprocess.run(
                [str(exe), 'lmstat', '-a', '-c', '27009@127.0.0.1'],
                capture_output=True, text=True, errors='replace', timeout=10,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)
            )
            rep = f"lmstat exit={proc.returncode}\n{proc.stdout}{proc.stderr}"
            is_up = (proc.returncode == 0 and 'license server UP' in rep and 'agileesofd: UP' in rep)
            return is_up, rep
        except Exception as exc:
            return False, f"lmstat 工具调用异常: {type(exc).__name__}: {exc}"

    def _port_open():
        try:
            with socket.create_connection(('127.0.0.1', 27009), timeout=2):
                return True
        except (OSError, TimeoutError) as exc:
            if exc.errno in (errno.ECONNREFUSED, errno.ETIMEDOUT) or getattr(exc, 'winerror', None) in (10061, 10060) or isinstance(exc, socket.timeout):
                return False
            record_license_failure(
                f"当前执行环境无法检测27009端口: {type(exc).__name__}: {exc}; "
                "不能据此判断本机服务离线，请检查执行上下文权限", "precheck")

    def _ready(report, confirmed=True):
        global _checked_at
        if not confirmed:
            # lmstat 工具失败不等于求解器授权失败；保留诊断，由真实checkout判定。
            check_path = FAILURE_PATH.with_name('ads_license_precheck.json')
            check_path.parent.mkdir(parents=True, exist_ok=True)
            check_path.write_text(json.dumps(dict(time=time.strftime('%Y-%m-%d %H:%M:%S'),
                port_open=True, report=report, decision='defer_to_solver_checkout'),
                ensure_ascii=False, indent=2), encoding='utf8')
            print(f"[WARN] 27009可达，但许可证状态工具未确认UP；由实际求解器检出判断。诊断: {check_path}", flush=True)
        FAILURE_PATH.unlink(missing_ok=True)
        _checked_at = time.monotonic()
        return True

    # 1. 优先只读探测当前服务状态
    is_up, report = _query_status() if exe.is_file() else (False, f"找不到许可证状态工具 {exe}")
    if is_up:
        return _ready(report)

    if _port_open():
        return _ready(report, confirmed=False)

    # 2. 仅端口明确拒绝连接时，尝试后台自愈一次；访问拒绝/超时均不启动服务。
    if lmgrd_exe.is_file() and os.path.exists(LICENSE_FILE):
        creationflags = 0
        startupinfo = None
        if os.name == 'nt':
            creationflags = 0x08000000 | 0x00000200 | 0x00000008
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = subprocess.SW_HIDE
        try:
            print("[ADS] 27009端口明确拒绝连接，尝试一次静默后台启动许可服务。", flush=True)
            subprocess.Popen(
                [str(lmgrd_exe), "-z", "-c", LICENSE_FILE, "-l", LOG_FILE],
                cwd=LMGRD_DIR,
                creationflags=creationflags,
                startupinfo=startupinfo,
                close_fds=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            for _ in range(10):
                time.sleep(0.3)
                is_up, report = _query_status()
                if is_up:
                    return _ready(report)
            if _port_open():
                return _ready(report, confirmed=False)
        except Exception as exc:
            if isinstance(exc, ADSLicenseError):
                raise
            report += f"\n后台启动失败: {type(exc).__name__}: {exc}"

    # 3. 若确实无法启动，记录失败并暂停流水线
    record_license_failure(f"27009连接被拒绝，尚未确认许可服务就绪。\n{report}", "precheck")

def restart_license_daemon():
    """当连接数满 (exit 120) 或服务无响应时，自愈重启 lmgrd 守护进程。"""
    print("[ADS License] 正在重启 lmgrd 守护进程以清理僵尸套接字连接...", flush=True)
    try:
        subprocess.run(['taskkill', '/IM', 'lmgrd.exe', '/F'], capture_output=True)
        subprocess.run(['taskkill', '/IM', 'agileesofd.exe', '/F'], capture_output=True)
    except Exception:
        pass
    time.sleep(0.5)
    lmgrd_exe = Path(LMGRD_DIR) / "lmgrd.exe"
    creationflags = 0
    startupinfo = None
    if os.name == 'nt':
        creationflags = 0x08000000 | 0x00000200 | 0x00000008
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = subprocess.SW_HIDE
    try:
        subprocess.Popen(
            [str(lmgrd_exe), "-z", "-c", LICENSE_FILE, "-l", LOG_FILE],
            cwd=LMGRD_DIR,
            creationflags=creationflags,
            startupinfo=startupinfo,
            close_fds=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
    except Exception as exc:
        print(f"[ADS License] 重启 lmgrd 异常: {exc}", flush=True)
    time.sleep(1.5)
    FAILURE_PATH.unlink(missing_ok=True)
    return ensure_license(force_check=True)

def ads_environment():
    env = os.environ.copy()
    root = config.ADS_ROOT
    env.update(
        HPEESOF_DIR=root,
        SIMARCH='win32_64',
        PYTHONHOME=os.path.join(root, 'tools/win32_64/python'),
        PYTHONPATH=os.path.join(root, 'tools/win32_64/python/Lib'),
        LM_LICENSE_FILE=config.ADS_LICENSE_SPEC,
        ADS_LICENSE_FILE=config.ADS_LICENSE_SPEC
    )
    paths = (
        'bin', 'lib/win32_64', 'circuit/lib.win32_64',
        'adsptolemy/lib.win32_64', 'adsptolemy/bin.win32_64',
        'tools/win32_64', 'tools/win32_64/python'
    )
    env['PATH'] = ';'.join(os.path.join(root, p) for p in paths) + ';' + env.get('PATH', '')
    return env

if __name__ == '__main__':
    ok = ensure_license(force_check=True)
    print("ADS 许可证状态：", "UP（27009 / agileesofd 就绪）" if ok else "异常")
