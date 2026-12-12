"""Vault の参照先とローカル保存を実機の鍵なしで検証する。"""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
PREFIX = "{{ playbook_dir }}/../../vault/"


def play(name):
    return yaml.safe_load((ROOT / "playbooks" / (name + ".yml")).read_text())[0]


def paths(name):
    return [path.removeprefix(PREFIX) for path in play(name)["vars_files"]]


class VaultTests(unittest.TestCase):
    def test_oidc(self):
        own = ["k3s/api.yml", "authentik/service.yml", "authentik/google.yml"]
        clients = play("k3s/authentik")["vars"]["authentik_oidc_client_secrets"]
        self.assertCountEqual(paths("k3s/authentik"), own + [
            client.replace("-", "_") + "/oidc.yml" for client in clients])
        for app in ("home_assistant", "nextcloud", "gravitee_am"):
            self.assertCountEqual(paths("k3s/" + app), ["k3s/api.yml", app + "/service.yml"])
        self.assertCountEqual(paths("k3s/comu"), [
            "k3s/api.yml", "comu/service.yml", "comu/oidc.yml",
            "home_assistant/service.yml", "livekit/service.yml"])

    def test_token_paths(self):
        self.assertCountEqual(paths("vm/k3s"), ["ssh/service.yml", "k3s/cluster.yml"])
        for entry, purpose in (("k3s_token", "api"), ("k3s_cluster_token", "cluster")):
            self.assertEqual(paths("utils/" + entry), ["ssh/service.yml"])
            self.assertEqual(play("utils/" + entry)["vars"]["k3s_vault_file"],
                             PREFIX + "k3s/" + purpose + ".yml")
        for file in (ROOT / "playbooks/k3s").glob("*.yml"):
            refs = paths("k3s/" + file.stem)
            self.assertNotIn("k3s/cluster.yml", refs)
            self.assertEqual("k3s/api.yml" in refs, file.stem != "litellm_manage")
            self.assertEqual("litellm/keys.yml" in refs, file.stem == "litellm_manage")

    def test_save_token(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            password = home / "password"
            password.write_text("test-vault-password\n")
            password.chmod(0o600)
            env = {"HOME": directory, "PATH": os.environ["PATH"], "LANG": "C.UTF-8",
                   "ANSIBLE_CONFIG": str(ROOT / "ansible.cfg"), "ANSIBLE_VAULT_PASSWORD_FILE": str(password)}
            path = home / "cluster.yml"
            api = home / "api.yml"
            api.write_bytes(b"untouched")
            tasks = [{"name": "模擬トークンを保存する",
                      "ansible.builtin.include_tasks": str(ROOT / "playbooks/utils/tasks/vault_k3s_write.yml")}]
            document = {"vault_k3s_cluster_token": "dummy-token-for-testing"}
            variables = {"k3s_vault_file": str(path), "k3s_vault_values": document,
                         "__k3s_vault_loaded": {"skipped": True}}
            fixture = [{"name": "ローカル保存を検証する", "hosts": "localhost", "connection": "local",
                        "gather_facts": False, "vars": variables, "tasks": tasks}]
            (home / "test.yml").write_text(yaml.safe_dump(fixture, allow_unicode=True))
            for attempt in range(2):
                result = subprocess.run(["ansible-playbook", "-i", "localhost,", "test.yml"], cwd=home,
                                        env=env, text=True, capture_output=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertNotIn(document["vault_k3s_cluster_token"], result.stdout + result.stderr)
                self.assertEqual(api.read_bytes(), b"untouched")
                if attempt == 0:
                    encrypted = path.read_bytes()
                    self.assertTrue(encrypted.startswith(b"$ANSIBLE_VAULT;"))
                else:
                    self.assertEqual(path.read_bytes(), encrypted)
            saved = subprocess.run(["ansible-vault", "view", str(path)], cwd=home, env=env,
                                   capture_output=True, check=True, timeout=15)
            self.assertEqual(yaml.safe_load(saved.stdout), document)
