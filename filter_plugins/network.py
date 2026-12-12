"""ホストと予約済み VIP が共有する VLAN ごとの ID を、実機へ接続せずに検査する。"""

from ansible.errors import AnsibleFilterError


def network_ids_valid(hosts, hostvars, servers):
    """制限対象外のホストも含め、一つのアドレスに複数の宣言があれば止める。"""
    addresses = {}
    vips = {}

    def reserve(vlan, number, name):
        if not isinstance(number, int) or isinstance(number, bool) or not 1 <= number <= 99:
            raise AnsibleFilterError(f"{name} の ID は 1〜99 の整数で指定してください")
        address = (vlan, number)
        if address in addresses:
            raise AnsibleFilterError(f"VLAN {vlan} の ID {number} が {addresses[address]} と {name} で重複しています")
        addresses[address] = name

    for name in hosts:
        row = hostvars[name]
        vlan = row.get("vlan")
        if not isinstance(vlan, int) or isinstance(vlan, bool) or not 1 <= vlan <= 255:
            raise AnsibleFilterError(f"{name} の vlan を確認してください")
        reserve(vlan, row.get("id"), name)
        if name in servers:
            for key in sorted(k for k in row if k.startswith("k3s_") and k.endswith("_vip_id")):
                if key not in vips:
                    reserve(vlan, row[key], key)
                    vips[key] = (vlan, row[key])
                elif not isinstance(row[key], int) or isinstance(row[key], bool) or vips[key] != (vlan, row[key]):
                    raise AnsibleFilterError(f"{name} の {key} がほかのサーバーと異なります")
    return True


class FilterModule:
    def filters(self):
        return {"network_ids_valid": network_ids_valid}
