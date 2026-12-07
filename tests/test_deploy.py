import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]
DEPLOY_MODULE_PATH = ROOT / "backend" / "services" / "deploy.py"


class DeploymentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config_stub = types.ModuleType("backend.config")
        config_stub.RENDER_HOOK = "https://render.example/deploy"
        config_stub.VERCEL_URL = "https://mark42.example"

        requests_stub = types.ModuleType("requests")

        class RequestException(Exception):
            pass

        class Timeout(RequestException):
            pass

        requests_stub.RequestException = RequestException
        requests_stub.Timeout = Timeout
        requests_stub.post = Mock()

        spec = importlib.util.spec_from_file_location("deploy_under_test", DEPLOY_MODULE_PATH)
        cls.deploy = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"backend.config": config_stub, "requests": requests_stub}):
            spec.loader.exec_module(cls.deploy)

        psutil_stub = types.ModuleType("psutil")
        deploy_stub = types.ModuleType("backend.services.deploy")
        deploy_stub.DeploymentError = cls.deploy.DeploymentError
        deploy_stub.deploy_mark_42 = Mock()
        handle_spec = importlib.util.spec_from_file_location(
            "handle_under_test",
            ROOT / "backend" / "services" / "handle.py",
        )
        cls.handle = importlib.util.module_from_spec(handle_spec)
        with patch.dict(
            sys.modules,
            {"psutil": psutil_stub, "backend.services.deploy": deploy_stub},
        ):
            handle_spec.loader.exec_module(cls.handle)

        class FakeRouter:
            def post(self, path):
                return lambda function: function

        fastapi_stub = types.ModuleType("fastapi")
        fastapi_stub.APIRouter = FakeRouter

        class ChatRequest:
            def __init__(self, message):
                self.message = message

        models_stub = types.ModuleType("backend.models")
        models_stub.ChatRequest = ChatRequest
        api_handle_stub = types.ModuleType("backend.services.handle")
        api_handle_stub.handle_command = Mock()
        command_spec = importlib.util.spec_from_file_location(
            "command_under_test",
            ROOT / "backend" / "api" / "command.py",
        )
        cls.command = importlib.util.module_from_spec(command_spec)
        with patch.dict(
            sys.modules,
            {
                "fastapi": fastapi_stub,
                "backend.models": models_stub,
                "backend.services.handle": api_handle_stub,
            },
        ):
            command_spec.loader.exec_module(cls.command)

    @staticmethod
    def completed(returncode=0):
        import subprocess

        return subprocess.CompletedProcess([], returncode, "", "")

    def success_subprocess_results(self):
        return [
            self.completed(),  # git add
            self.completed(1),  # staged changes exist
            self.completed(),  # git commit
            self.completed(),  # git push
        ]

    def test_deploy_returns_structured_success_after_git_and_hook_succeed(self):
        response = Mock()
        response.raise_for_status.return_value = None
        with (
            patch.object(self.deploy.subprocess, "run", side_effect=self.success_subprocess_results()) as run,
            patch.object(self.deploy.requests, "post", return_value=response) as post,
        ):
            result = self.deploy.deploy_mark_42()

        self.assertEqual(
            result,
            {
                "success": True,
                "response": "Mark 42 deployed. All systems online, sir.",
                "action": {"type": "open_url", "url": "https://mark42.example"},
            },
        )
        self.assertEqual(run.call_count, 4)
        post.assert_called_once_with("https://render.example/deploy", timeout=(5, 30))

    def test_git_failure_does_not_trigger_render_or_return_success(self):
        with (
            patch.object(self.deploy.subprocess, "run", return_value=self.completed(1)),
            patch.object(self.deploy.requests, "post") as post,
        ):
            with self.assertRaises(self.deploy.DeploymentError):
                self.deploy.deploy_mark_42()

        post.assert_not_called()

    def test_render_failure_does_not_return_success(self):
        with (
            patch.object(
                self.deploy.subprocess,
                "run",
                side_effect=self.success_subprocess_results(),
            ),
            patch.object(
                self.deploy.requests,
                "post",
                side_effect=self.deploy.requests.RequestException,
            ),
        ):
            with self.assertRaises(self.deploy.DeploymentError):
                self.deploy.deploy_mark_42()

    def test_render_http_error_does_not_return_success(self):
        response = Mock()
        response.raise_for_status.side_effect = self.deploy.requests.RequestException
        with (
            patch.object(
                self.deploy.subprocess,
                "run",
                side_effect=self.success_subprocess_results(),
            ),
            patch.object(self.deploy.requests, "post", return_value=response),
        ):
            with self.assertRaises(self.deploy.DeploymentError):
                self.deploy.deploy_mark_42()

    def test_push_failure_does_not_trigger_render(self):
        subprocess_results = [
            self.completed(),
            self.completed(1),
            self.completed(),
            self.completed(1),
        ]
        with (
            patch.object(self.deploy.subprocess, "run", side_effect=subprocess_results),
            patch.object(self.deploy.requests, "post") as post,
        ):
            with self.assertRaises(self.deploy.DeploymentError):
                self.deploy.deploy_mark_42()

        post.assert_not_called()

    def test_missing_deployment_url_fails_before_git_operations(self):
        with (
            patch.object(self.deploy, "VERCEL_URL", ""),
            patch.object(self.deploy.subprocess, "run") as run,
        ):
            with self.assertRaises(self.deploy.DeploymentError):
                self.deploy.deploy_mark_42()

        run.assert_not_called()

    def test_malformed_deployment_url_fails_before_git_operations(self):
        with (
            patch.object(self.deploy, "VERCEL_URL", "https://user:pass@mark42.example"),
            patch.object(self.deploy.subprocess, "run") as run,
        ):
            with self.assertRaises(self.deploy.DeploymentError):
                self.deploy.deploy_mark_42()

        run.assert_not_called()

    def test_invalid_mark_is_handled_without_running_deployment(self):
        result = self.handle.handle_command("Deploy Mark 43")

        self.assertEqual(result["success"], False)
        self.assertIn("not configured", result["response"])
        self.assertIsNone(result["action"])
        self.handle.deploy_mark_42.assert_not_called()

    def test_deploy_syntax_error_is_reported_without_running_deployment(self):
        result = self.handle.handle_command("Deploy Mark")

        self.assertEqual(result["success"], False)
        self.assertIn("valid project mark", result["response"])
        self.handle.deploy_mark_42.assert_not_called()

    def test_command_endpoint_preserves_structured_deployment_result(self):
        expected = {
            "handled": True,
            "success": True,
            "response": "Mark 42 deployed. All systems online, sir.",
            "action": {"type": "open_url", "url": "https://mark42.example"},
        }
        self.command.handle_command.return_value = {
            "success": True,
            "response": expected["response"],
            "action": expected["action"],
        }

        result = self.command.command(self.command.ChatRequest("Deploy Mark 42"))

        self.assertEqual(result, expected)

    def test_command_endpoint_marks_unknown_input_unhandled(self):
        self.command.handle_command.return_value = None

        result = self.command.command(self.command.ChatRequest("Hello Jarvis"))

        self.assertEqual(
            result,
            {"handled": False, "success": False, "response": None, "action": None},
        )


if __name__ == "__main__":
    unittest.main()
