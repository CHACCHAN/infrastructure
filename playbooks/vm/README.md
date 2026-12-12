# playbooks/vm

VM の中を SSH で設定する。VM の作成は [playbooks/pve](../pve/README.md)。設計は [docs/design/k3s.md](../../docs/design/k3s.md)。

**実機の VM を変更する。** 実行は、実行を頼まれたときだけ行う([AGENTS.md](../../AGENTS.md) の安全規則)。

## playbook

| playbook | 内容 | 実行例 |
| --- | --- | --- |
| `k3s.yml` | グループ `k3s` の VM に、OS の共通設定([vm](../../roles/vm/README.md))と k3s の構築([vm_k3s](../../roles/vm_k3s/README.md))をする | `ansible-playbook playbooks/vm/k3s.yml [-l k3s01] 2>&1 \| cat` |

## 前提

- `playbooks/pve/provision.yml` で VM が作られ、起動している。
- 開発マシンから VM へ、SSH(22)で届く(VLAN をまたぐ経路がルータで通っている)。
- `vault/ssh/service.yml` に秘密鍵があり、対の公開鍵が `inventory/group_vars/all/ssh.yml` にある([vault/README.md](../../vault/README.md))。

## ディスクを拡張する

手順は [playbooks/pve/README.md](../pve/README.md#ディスクを拡張する)。Proxmox 側でディスクを広げたあとにこの playbook を流すと、`vm` ロールがルートのパーティションと ext4 を広げる。広げる余地が無ければ変更しない。

## SSH 鍵の扱い

秘密鍵は、開発マシンの `~/.ssh` ではなく vault から取り出す。実行の間だけ `/dev/shm` に 0600 で書き出し、終わると消す。消せなかった場合は、次の実行の初めに消す。

ホスト鍵は自動では登録しない。ホスト鍵の確認を有効にして実行するときは(開発コンテナは `ANSIBLE_HOST_KEY_CHECKING=False` で無効にしている)、新しく作った VM や、作り直した VM に初めて流す前に、実行する側の known_hosts(ssh が読むのはユーザーのホーム。`$HOME` と違うことがある)の古い行を `ssh-keygen -R <IP>` で消し、`ssh-keyscan <IP> >> ~/.ssh/known_hosts` で足す。登録が無いと「VM に入れるようになるまで待つ」が `Host key verification failed` のまま 10 分待って止まる。

## 確かめる

```sh
ansible-playbook --syntax-check playbooks/vm/k3s.yml
```

実行後の確認は、各ロールの `verify` が行う(`vm_k3s`: ノードの Ready、API の VIP の応答)。

## 注意

- `playbooks/vm/` の playbook を同時に複数実行しない(実行の初めに、ほかの実行の秘密鍵まで消すため)。
- `k3s.yml` は、1台ずつ(グループの先頭から)実行する。先に `playbooks/utils/k3s_cluster_token.yml` で、クラスタのトークンを `vault/k3s/cluster.yml` に入れておく([vm_k3s](../../roles/vm_k3s/README.md))。

- 新規構築時だけ [トークン作成手順](../utils/README.md#k3s_cluster_tokenyml) に沿って `-l k3s01 -e k3s_init_confirm=k3s01` を指定する。通常更新では確認値を付けない。再起動保留時は [vm_k3s の注意点](../../roles/vm_k3s/README.md#注意) を参照する。
