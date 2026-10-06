# -*- coding: utf-8 -*-
"""
自动电源与显示器管理工具 (Power & Display Manager)
项目负责人: 柳锐凯
功能:
  在自动化演化算法、HFSS 批量全波仿真或夜间长时间测试脚本最后调用，
  任务结束后自动关闭屏幕省电休眠，后台仿真进程完全不受影响。
使用方式:
  from tools.power_manager import turn_off_screen
  # 在跑完长测试之后调用:
  turn_off_screen(delay_seconds=3)
"""

import subprocess
import time
import sys

def turn_off_screen(delay_seconds: int = 2):
    """
    调用 Windows API 立即熄灭显示器 (省电息屏)
    :param delay_seconds: 延迟秒数 (留出用户松开键盘鼠标的缓冲时间，防止误唤醒)
    """
    print(f"\n[PowerManager] 任务已执行完毕！将于 {delay_seconds} 秒后自动关闭显示器进入省电休眠...")
    print("[PowerManager] 提示：屏幕熄灭后，晃动鼠标或按键盘任意键即可随时恢复点亮 (后台进程不受影响)。\n")
    sys.stdout.flush()
    
    if delay_seconds > 0:
        time.sleep(delay_seconds)
        
    ps_cmd = (
        'Add-Type \'using System; using System.Runtime.InteropServices; '
        'public class M { '
        '[DllImport("user32.dll")] public static extern int SendMessage(IntPtr h, uint m, IntPtr w, IntPtr l); '
        '[DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l); '
        '}\'; '
        '[M]::SendMessage([IntPtr](-1), 0x0112, [IntPtr]0xF170, [IntPtr]2); '
        '[M]::PostMessage([IntPtr](-1), 0x0112, [IntPtr]0xF170, [IntPtr]2)'
    )
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], check=True)
    except Exception as e:
        print(f"[PowerManager] 息屏命令执行失败: {e}")


if __name__ == "__main__":
    print("--- 正在执行 3 秒后息屏测试 ---")
    turn_off_screen(delay_seconds=3)
