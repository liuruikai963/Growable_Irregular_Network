import subprocess
import sys
import os

CLI_SCRIPT = r"C:\Users\27277\.qwen\qwen_cli.py"

def main():
    if len(sys.argv) < 2:
        print("Usage: python call_qwen.py <prompt> [--deepseek | --qwen | --glm | --model <name>]")
        sys.exit(1)

    cmd = [sys.executable, CLI_SCRIPT] + sys.argv[1:]
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", env=env)
    if result.stdout:
        print(result.stdout)
    if result.stderr:
        print(result.stderr, file=sys.stderr)
    sys.exit(result.returncode)

if __name__ == "__main__":
    main()
