"""実際の条件式と生成マニフェストを、実機や秘密情報なしで検証する。"""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]


def load(name):
    return yaml.safe_load((ROOT / name).read_text())


def assertion(expression):
    return {"name": "条件を確認する", "ansible.builtin.assert": {"that": expression}}


class InfrastructureGuards(unittest.TestCase):
    def check_assertions(self, tasks, variables, success=True):
        for task in tasks:
            self.assertIn("ansible.builtin.assert", task)
        play = [{"name": "模擬環境で条件を検証する", "hosts": "first", "connection": "local",
                 "gather_facts": False, "vars": variables, "tasks": tasks}]
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            inventory = {"k3s": {"vars": {"vlan": 12, "k3s_api_vip_id": 6}, "hosts": {
                name: {"id": i, "ansible_host": f"192.0.2.{i}"} for i, name in enumerate(["first", "second", "third"], 1)}}}
            (home / "inventory.yml").write_text(yaml.safe_dump(inventory))
            (home / "test.yml").write_text(yaml.safe_dump(play, allow_unicode=True))
            result = subprocess.run(
                ["ansible-playbook", "--check", "-i", "inventory.yml", "test.yml"], cwd=home,
                env={"HOME": directory, "PATH": os.environ["PATH"], "LANG": "C.UTF-8",
                     "ANSIBLE_CONFIG": str(ROOT / "ansible.cfg")},
                text=True, capture_output=True, timeout=30)
            output = result.stdout + result.stderr
            self.assertEqual(result.returncode, 0 if success else 2, output)
            if not success:
                self.assertIn(tasks[-1]["ansible.builtin.assert"].get("fail_msg", "").split("。")[0], output)

    def test_preflight_uses_all_hosts(self):
        self.check_assertions([load("playbooks/pve/provision.yml")[0]["tasks"][0]], {})

    def test_require_confirmation(self):
        check = next(t for t in load("roles/vm_k3s/tasks/validate.yml")
                     if "k3s_init_confirm" in str(t.get("ansible.builtin.assert", {})))
        for exists, confirm, success in [(False, "", False), (False, "second", False),
                                         (False, "first", True), (True, "", True)]:
            self.check_assertions([check], {"__k3s_is_init": True, "__k3s_data": {"stat": {"exists": exists}},
                                            "k3s_init_confirm": confirm}, success)

    def test_etcd_voters(self):
        guard = next(t for t in load("roles/vm_k3s/tasks/restart.yml") if "block" in t)
        members = [{"clientURLs": [f"https://192.0.2.{i}:2379"]} for i in range(1, 4)]
        for content, valid in [(members, True), (members[:2], False), (members[1:], False),
                               (members[:2] + [dict(members[2], isLearner=True)], False),
                               (members[:2] + [members[1]], False)]:
            with self.subTest(members=content):
                self.check_assertions([guard["block"][1]], {
                    **guard["vars"], "__k3s_member_list": {"stdout": json.dumps({"members": content})}}, valid)

    def test_policy_order_and_lan_paths(self):
        tasks = load("roles/k3s/tasks/main.yml")
        preflight = tasks[:next(i for i, task in enumerate(tasks) if "block" in task)]
        apply = next(t for t in tasks[len(preflight)]["block"] if "module_defaults" in t)["block"]
        policy = next(i for i, t in enumerate(apply) if "__helm_early_policies" in t.get("loop", ""))
        secret = next(i for i, t in enumerate(apply) if t.get("kubernetes.core.k8s", {}).get("force"))
        helm = next(i for i, t in enumerate(apply) if "kubernetes.core.helm" in t)
        self.assertLess(policy, secret)
        self.assertLess(secret, helm)
        common = {**load("roles/k3s/defaults/main.yml"), **load("roles/k3s/vars/main.yml"),
                  "helm_network_policies": {"cloudflared": [], "cliproxy": []}}
        cloud = {**common, **load("roles/k3s_cloudflared/defaults/main.yml"),
                 **load("roles/k3s_cloudflared/vars/main.yml"),
                 **load("roles/k3s_cloudflared/tasks/main.yml")[0]["vars"]}
        self.check_assertions(preflight + [assertion([
            "__helm_early_policies | map(attribute='spec.policyTypes') | flatten == ['Egress', 'Ingress']",
            apply[policy - 1]["when"][-1],
        ])], cloud)
        proxy = {**common, **load("roles/k3s_cliproxy/defaults/main.yml"),
                 **load("roles/k3s_cliproxy/tasks/main.yml")[-1]["vars"], "cliproxy_host": "app.example.com",
                 "helm_secrets": [], "__cliproxy_chart_path": "chart"}
        self.check_assertions(preflight + [assertion([
            "__helm_ingress_manifests[0].metadata.name == 'cliproxy'",
            "__helm_ingress_manifests[0].spec.rules[0].http.paths | map(attribute='path') | list == "
            "['/management.html', '/v8/management', '/v0/management', '/outpost.goauthentik.io']",
            "__helm_ingress_manifests[0].metadata.annotations['traefik.ingress.kubernetes.io/router.middlewares'] "
            "== 'authentik-forward-auth@kubernetescrd'",
            "__helm_tunnel_routes | length == 0",
        ])], proxy)
        self.check_assertions([assertion(
            "__helm_ingress_manifests[0].spec.rules[0].http.paths[0].path == '/'")],
            {**common, "helm_release_name": "demo", "helm_namespace": "demo",
             "helm_ingress": {"host": "app.example.com", "service_port": 80}})
