"""VM のパッケージ指定と、クラスタへ接続する前の Secret 検証を確かめる。"""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]


class RoleInputTests(unittest.TestCase):
    def run_assertions(self, tasks, variables, *args):
        # 実際のパッケージ操作や API 接続を含むタスクは実行しない。
        for task in tasks:
            self.assertIn("ansible.builtin.assert", task)
        play = {"name": "ロールの入力を検証する", "hosts": "localhost", "connection": "local",
                "gather_facts": False, "vars": variables, "tasks": tasks}
        with tempfile.TemporaryDirectory() as home:
            path = Path(home) / "play.yml"
            path.write_text(yaml.safe_dump([play], allow_unicode=True))
            return subprocess.run(
                ["ansible-playbook", "-i", "localhost,", "--check", str(path), *args],
                env={"HOME": home, "PATH": os.environ["PATH"], "LANG": "C.UTF-8",
                     "ANSIBLE_CONFIG": str(ROOT / "ansible.cfg")},
                text=True, capture_output=True, timeout=30,
            )

    def test_vm_packages_preserve_versions_and_cli_overrides(self):
        tasks = yaml.safe_load((ROOT / "roles/vm/tasks/install.yml").read_text())
        apt, = [task for task in tasks if "ansible.builtin.apt" in task]
        check = {"name": "APT に渡すパッケージを確認する",
                 "vars": {**apt.get("vars", {}), "packages": apt["ansible.builtin.apt"]["name"]},
                 "ansible.builtin.assert": {"that": "packages == expected"}}
        required = ["qemu-guest-agent", "cloud-guest-utils"]
        pinned = ["qemu-guest-agent=1.0", "cloud-guest-utils>=2.0"]
        for packages, expected in [
            ([], required),
            (["curl", "curl", "qemu-guest-agent"], ["curl", *required]),
            (pinned, pinned),
            ("curl", ["curl", *required]),
            ("curl,git", ["curl", "git", *required]),
            ("curl,qemu-guest-agent=1.0", ["curl", "qemu-guest-agent=1.0", "cloud-guest-utils"]),
        ]:
            with self.subTest(packages=packages):
                variables = {"expected": expected}
                args = []
                if isinstance(packages, str):
                    args = ["-e", f"vm_packages={packages}"]
                else:
                    variables["vm_packages"] = packages
                result = self.run_assertions([check], variables, *args)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_validate_secrets_before_connecting(self):
        tasks = yaml.safe_load((ROOT / "roles/k3s/tasks/main.yml").read_text())
        connection = next(i for i, task in enumerate(tasks) if "block" in task)
        checks = tasks[:connection]
        secret = {"apiVersion": "v1", "kind": "Secret", "metadata": {"name": "demo"},
                  "data": {"test": "aGlkZGVu"}}
        for secrets, valid in [
            ([], True),
            ([secret], True),
            ([{}], False),
            ([secret, {}], False),
            ([{**secret, "kind": "ConfigMap"}], False),
            ([{**secret, "metadata": {}}], False),
            ([{**secret, "metadata": {"name": "  "}}], False),
        ]:
            with self.subTest(secrets=secrets):
                result = self.run_assertions(checks, {
                    "helm_secrets": secrets, "helm_ingress": {}, "__helm_routes": [],
                    "helm_network_policy": False, "helm_chart": "demo", "helm_chart_version": "1.0.0",
                })
                output = result.stdout + result.stderr
                self.assertNotIn(secret["data"]["test"], output)
                self.assertEqual(result.returncode, 0 if valid else 2, output)
                if not valid:
                    self.assertIn("helm_secrets", output)
