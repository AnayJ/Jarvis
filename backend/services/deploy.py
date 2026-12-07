import subprocess
from pathlib import Path
from urllib.parse import urlparse

import requests
from backend.config import RENDER_HOOK, VERCEL_URL


class DeploymentError(Exception):
    pass


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SUCCESS_MESSAGE = "Mark 42 deployed. All systems online, sir."


def _validated_deployment_url():
    if not VERCEL_URL:
        raise DeploymentError("The deployment URL is not configured.")

    try:
        parsed_url = urlparse(VERCEL_URL)
        parsed_url.port
    except ValueError as error:
        raise DeploymentError("The configured deployment URL is invalid.") from error

    if (
        parsed_url.scheme != "https"
        or not parsed_url.hostname
        or parsed_url.username
        or parsed_url.password
        or any(character.isspace() for character in VERCEL_URL)
    ):
        raise DeploymentError("The configured deployment URL is invalid.")

    return VERCEL_URL


def run_command(command, timeout=60):
    try:
        result = subprocess.run(
            command,
            cwd=REPOSITORY_ROOT,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise DeploymentError(f"Deployment timed out while running {command[0]}.") from error
    except OSError as error:
        raise DeploymentError(f"Could not run {command[0]} for deployment.") from error

    if result.returncode:
        raise DeploymentError(f"Deployment failed while running {command[0]}.")

    return result.stdout


def trigger_render():
    if not RENDER_HOOK:
        raise DeploymentError("The deployment service is not configured.")

    try:
        response = requests.post(RENDER_HOOK, timeout=(5, 30))
        response.raise_for_status()
    except requests.Timeout as error:
        raise DeploymentError("The deployment service timed out.") from error
    except requests.RequestException as error:
        raise DeploymentError("The deployment service could not be reached.") from error


def deploy_mark_42():
    deployment_url = _validated_deployment_url()

    run_command(["git", "add", "."])
    try:
        staged_changes = subprocess.run(
            ["git", "diff", "--cached", "--quiet"],
            cwd=REPOSITORY_ROOT,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise DeploymentError("Deployment timed out while checking staged changes.") from error
    except OSError as error:
        raise DeploymentError("Could not check staged changes for deployment.") from error
    if staged_changes.returncode == 1:
        run_command(["git", "commit", "-m", "Deploy Mark 42"])
    elif staged_changes.returncode != 0:
        raise DeploymentError("Could not check staged changes for deployment.")

    run_command(["git", "push", "origin", "main"])
    trigger_render()

    return {
        "success": True,
        "response": SUCCESS_MESSAGE,
        "action": {"type": "open_url", "url": deployment_url},
    }
