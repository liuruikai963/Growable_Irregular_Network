import subprocess, sys, json, os

SCRIPT = r"C:\Users\27277\.trae-cn\plugins\trae-remote-official\pdf-monster\0.1.0\skills\pdf-monster\scripts\analyze_pdf.py"
PDF = r"D:\study\research\text\不规则微带线\new\Automated_Broadband_Power_Amplifier_Design_via_Circuit-Graph_Evolution_and_Layout-Aware_Synthesis.pdf"
OUT = r"D:\study\research\project\HFSS\Growable_Irregular_Network\scratch\chen_pdf_analysis.json"

# 仅保留 stdout，把解析 JSON 落到文件
env = dict(os.environ, PYTHONIOENCODING="utf-8")
p = subprocess.run(
    [sys.executable, SCRIPT, PDF, "--render-pages", "none", "--no-extract-images", "--ocr", "never", "--json"],
    capture_output=True, text=True, encoding="utf-8", env=env,
)
# 去掉 fitz deprecation warning 前缀行（第一行非 JSON 起始行）
marker = '"schema_version"'
idx = p.stdout.find(marker)
if idx < 0:
    raise SystemExit("JSON schema marker not found")
json_str = p.stdout[idx:]
# 找到其所在行的行首
line_start = p.stdout.rfind("\n", 0, idx) + 1
with open(OUT, "w", encoding="utf-8") as f:
    f.write("{\n" + p.stdout[line_start:])

print("RETCODE", p.returncode)
print("STDERR_TAIL", p.stderr[-300:] if p.stderr else "(none)")
print("STDOUT_LEN", len(p.stdout))