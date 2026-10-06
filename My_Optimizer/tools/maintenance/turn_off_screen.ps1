# ==============================================================================
# 自动息屏工具 (Turn Off Monitor / Screen Standby)
# 项目负责人: 柳锐凯
# 适用场景: 夜间无人值守挂机跑 HFSS/ADS 仿真或自动化演化测试，任务完成后自动关闭显示器
# 唤醒方式: 晃动鼠标或按键盘任意键即可立刻唤醒点亮屏幕 (后台进程不受任何影响)
# ==============================================================================

Write-Host "==================================================" -ForegroundColor Cyan
Write-Host "[PowerManager] 任务已完成，即将关闭显示器进入息屏省电状态..." -ForegroundColor Green
Write-Host "[PowerManager] 提示：晃动鼠标或按任意键盘键即可恢复点亮！" -ForegroundColor Yellow
Write-Host "==================================================" -ForegroundColor Cyan

# 预留 2 秒缓冲时间，避免按键回弹或鼠标微动直接唤醒
Start-Sleep -Seconds 2

Add-Type @"
using System;
using System.Runtime.InteropServices;
public class MonitorManager {
    [DllImport("user32.dll")]
    public static extern int SendMessage(IntPtr hWnd, uint Msg, IntPtr wParam, IntPtr lParam);
    [DllImport("user32.dll")]
    public static extern bool PostMessage(IntPtr hWnd, uint Msg, IntPtr wParam, IntPtr lParam);
}
"@

# [IntPtr](-1) = HWND_BROADCAST (在 64 位 Windows 下必须为 -1 才能正确广播到桌面所有窗口)
# 0x0112 = WM_SYSCOMMAND (系统控制指令)
# 0xF170 = SC_MONITORPOWER (显示器电源管理)
# 2 = Monitor Power Off (物理关闭显示器背光)
[MonitorManager]::SendMessage([IntPtr](-1), 0x0112, [IntPtr]0xF170, [IntPtr]2)
[MonitorManager]::PostMessage([IntPtr](-1), 0x0112, [IntPtr]0xF170, [IntPtr]2)