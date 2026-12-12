"""実インベントリの宣言と、不正な合成データの両方で検査する。"""

import json
import subprocess
import unittest
from pathlib import Path

from ansible.errors import AnsibleFilterError
from filter_plugins.network import network_ids_valid


class NetworkTests(unittest.TestCase):
    def test_inventory(self):
        raw = subprocess.check_output(["ansible-inventory", "--list"], cwd=Path(__file__).resolve().parents[1])
        inventory = json.loads(raw)
        hosts = inventory["_meta"]["hostvars"]
        self.assertTrue(network_ids_valid(hosts, hosts, inventory["k3s"]["hosts"]))

    def test_shared_address_space(self):
        host = {"id": 1, "vlan": 12, "k3s_api_vip_id": 6}
        for number in (0, -1, 100, "01", True, 6, 1):
            with self.subTest(number=number), self.assertRaises(AnsibleFilterError):
                hosts = {"a": host, "b": {"id": number, "vlan": 12}}
                network_ids_valid(hosts, hosts, ["a"])
        hosts = {"a": host, "b": {"id": 1, "vlan": 10}}
        self.assertTrue(network_ids_valid(hosts, hosts, ["a"]))

    def test_reserved_ids(self):
        for extra in ({"k3s_livekit_vip_id": 6}, {"k3s_api_vip_id": 99}, {"k3s_api_vip_id": 6.0}):
            with self.subTest(extra=extra), self.assertRaises(AnsibleFilterError):
                common = {"vlan": 12, "k3s_api_vip_id": 6}
                hosts = {"a": dict(common, id=1), "b": {**common, "id": 2, **extra}}
                network_ids_valid(hosts, hosts, ["a", "b"])
