import sys
import webbrowser
import subprocess
import requests
from backend.config import *

MARK_42_URL = "https://fitness-tracker-vb2x.vercel.app"


def open_mark_42():
    if sys.platform == "darwin":
        subprocess.run(["/usr/bin/open", "-g", MARK_42_URL], check=True)
    elif not webbrowser.open(MARK_42_URL):
        raise RuntimeError("Could not open the Mark 42 website")


def run_command(cmd):
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    return result.stdout + result.stderr


def trigger_render():
    try:
        requests.post(RENDER_HOOK)
        # return "Render deployment triggered"
    except Exception as e:
        return f"Render deploy failed: {str(e)}"


def deploy_mark_42():
    run_command("git add .")
    run_command('git commit -m "Deploy Mark 42"')
    run_command("git push origin main")

    trigger_render()

    return "Mark 42 deployed. All systems online sir."
