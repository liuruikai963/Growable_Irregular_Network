import subprocess
import os

ps_code = r'''
$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut("D:\27277\Desktop\Zotero.lnk")
$Shortcut.TargetPath = "D:\person_download_old\zotero\zotero.exe"
$Shortcut.WorkingDirectory = "D:\person_download_old\zotero"
$Shortcut.Save()
'''

with open("temp_shortcut.ps1", "w", encoding="utf-8") as f:
    f.write(ps_code)

subprocess.run(["powershell", "-ExecutionPolicy", "Bypass", "-File", "temp_shortcut.ps1"], check=True)
if os.path.exists("temp_shortcut.ps1"):
    os.remove("temp_shortcut.ps1")

shortcut_path = r"D:\27277\Desktop\Zotero.lnk"
print("Shortcut created:", os.path.exists(shortcut_path))
