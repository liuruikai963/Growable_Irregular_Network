# -*- coding: utf-8 -*-
"""
ADS License Manager & Self-Healing Watchdog
针对服务器重启/掉线场景设计：自动检测并守护后台 Keysight ADS 许可证服务 (lmgrd.exe + agileesofd.exe)。
精准识别 ADS 专用端口 27009 与 agileesofd 进程，彻底避免与其他 FlexLM 服务 (如 SolidWorks) 产生假判定。
"""
import os
import sys
import time
import socket
import subprocess

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

LICENSE_FILE = r"D:\study\scientific research\ADS\license.lic"
LMGRD_DIR = r"D:\study\scientific research\ADS\EEsof_License_Tools\bin\win32_64"
LMGRD_EXE = os.path.join(LMGRD_DIR, "lmgrd.exe")
LOG_FILE = r"D:\study\scientific research\ADS\ads_lic.log"
ADS_PORT = 27009


def is_port_open(host: str = "127.0.0.1", port: int = ADS_PORT, timeout: float = 0.5) -> bool:
    """测试 ADS 许可证端口 (默认 27009) 是否正在监听"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect((host, port))
            return True
    except Exception:
        return False


def is_agileesofd_running() -> bool:
    """检测 Keysight 专属 Vendor 守护进程 (agileesofd.exe) 是否存活"""
    try:
        res = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq agileesofd.exe"],
            capture_output=True,
            text=True,
            timeout=3
        )
        return "agileesofd.exe" in res.stdout
    except Exception:
        return False


def is_ads_license_active() -> bool:
    """综合判断 ADS 许可证是否真正可用 (端口已通且 Vendor Daemon 存活)"""
    return is_port_open() and is_agileesofd_running()


def ensure_license() -> bool:
    """
    检查并确保 ADS FlexLM 许可证守护进程处于活跃就绪状态。
    如果检测到掉线或服务器重启后未运行，自动以独立后台守护进程模式拉起。
    """
    if is_ads_license_active():
        return True

    lmutil_exe = os.path.join(LMGRD_DIR, "lmutil.exe")
    if not os.path.exists(LMGRD_EXE) or not os.path.exists(LICENSE_FILE):
        print(f"[License 看门狗] 错误: 找不到 lmgrd.exe 或 license.lic")
        return False

    # 若 lmgrd 端口通但 agileesofd 掉了，使用 lmreread 命令让 lmgrd 瞬间复活 vendor daemon
    if is_port_open() and not is_agileesofd_running():
        print("[License 看门狗] 检测到 lmgrd 端口在线但 agileesofd 掉线，正在执行 lmreread 复活 Vendor Daemon...")
        try:
            subprocess.run(
                [lmutil_exe, "lmreread", "-c", f"{ADS_PORT}@127.0.0.1"],
                cwd=LMGRD_DIR,
                capture_output=True,
                timeout=5
            )
            time.sleep(1.0)
            if is_ads_license_active():
                print("[License 看门狗] [成功] agileesofd 已成功自愈复活！")
                return True
        except Exception as e:
            print(f"[License 看门狗] lmreread 异常: {e}")

    print("[License 看门狗] 检测到 ADS 许可证服务未运行，正在以纯后台隐形模式拉起...")
    try:
        creationflags = 0
        startupinfo = None
        if os.name == 'nt':
            # CREATE_NO_WINDOW (0x08000000) + CREATE_NEW_PROCESS_GROUP (0x200) + DETACHED_PROCESS (0x8)
            creationflags = 0x08000000 | 0x00000200 | 0x00000008
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = subprocess.SW_HIDE

        subprocess.Popen(
            [LMGRD_EXE, "-z", "-c", LICENSE_FILE, "-l", LOG_FILE],
            cwd=LMGRD_DIR,
            creationflags=creationflags,
            startupinfo=startupinfo,
            close_fds=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        
        # 等待守护进程完成 TCP 端口绑定 (最多重试 10 次，共 3.0 秒)
        for _ in range(10):
            time.sleep(0.3)
            if is_ads_license_active():
                print("[License 看门狗] [成功] ADS 许可证后台守护进程已静默就绪 (端口 27009 / agileesofd)！")
                return True

        print("[License 看门狗] [警告] 已尝试拉起许可证进程，但端口未及时响应，请检查日志: " + LOG_FILE)
        return False
    except Exception as e:
        print(f"[License 看门狗] 启动异常: {e}")
        return False


if __name__ == '__main__':
    ok = ensure_license()
    print("ADS License 状态:", "正常就绪" if ok else "异常/未连接")
