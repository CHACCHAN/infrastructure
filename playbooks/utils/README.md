# playbooks/utils

単発で使うツール。繰り返し流す前提ではない。

**実機を変更する。** 実行は、実行を頼まれたときだけ行う([AGENTS.md](../../AGENTS.md) の安全規則)。

## playbook

| playbook | 内容 | 実行例 |
| --- | --- | --- |
| `litellm_key.yml` | LiteLLM のキーを明示的に発行・利用停止・再開・ローテーションする([確認値と手順](../../roles/k3s_litellm/README.md)) | `ansible-playbook playbooks/utils/litellm_key.yml --check -e litellm_key_name=gravitee -e litellm_key_action=block 2>&1 \| cat` |
| `k3s_token.yml` | k3s に ServiceAccount(`cluster-admin`)と長期トークンを作り、トークンと認証局の証明書を `vault/k3s/api.yml` に暗号化して保存する | `ansible-playbook playbooks/utils/k3s_token.yml 2>&1 \| cat` |
| `k3s_cluster_token.yml` | k3s のクラスタのトークン(サーバーの参加に使う)を `vault/k3s/cluster.yml` に保存する。クラスタが動いていれば先頭のホストのトークンを写し、無ければ新しく作る | `ansible-playbook playbooks/utils/k3s_cluster_token.yml 2>&1 \| cat` |
| `k3s_app_remove.yml` | クラスタからアプリを取り除く(Helm のリリースと namespace を消す) | `ansible-playbook playbooks/utils/k3s_app_remove.yml -e k3s_app_remove_namespace=<名前> -e k3s_app_remove_confirm=<名前> 2>&1 \| cat` |

暗号化して保存する共通タスクは `tasks/vault_write.yml`。暗号文だけを一時ファイルに置き、秘密を標準入力から暗号化して保存する。

## k3s_token.yml

- 初回の1回だけ行う。`vault/k3s/api.yml` に `vault_k3s_api_token` があれば何もしない。控えを取り直すときは、その変数を消してから実行する。クラスタ側の Secret はそのまま使うため、これだけでは古いトークンは失効しない。
- k3s01 に SSH し、ノード上の管理用 kubeconfig(`k3s kubectl`)を使う。SSH の鍵は [playbooks/vm](../vm/README.md) と同じ。
- 作ったトークンは [k3s](../../roles/k3s/README.md) ロールが使う。

## k3s_cluster_token.yml

- k3s01 に SSH し、`/var/lib/rancher/k3s/server/token` を読む。クラスタが動いていれば、そのトークン(`K10<認証局のハッシュ>::server:<秘密>`)を `vault_k3s_cluster_token` に保存する。同じ値なら何もしない。API の認証情報は読み書きしない。
- クラスタがまだ無く、vault にも無ければ、秘密だけを新しく作る。クラスタを一から作るときは、これを実行し、`playbooks/vm/k3s.yml -l k3s01 -e k3s_init_confirm=k3s01` で先頭のホストを構築してから、もう一度実行する(参加するホストが、認証局のハッシュで参加先を確かめられるようにするため)。
- トークンは [vm_k3s](../../roles/vm_k3s/README.md) が使う。

## k3s の認証情報が漏れたとき

- **API トークン**は `cluster-admin` 権限を持つ。別の信頼できる管理経路を確保し、管理者が対象クラスタと ServiceAccount を確認した上で、該当する[トークンの Secret](https://kubernetes.io/docs/concepts/security/service-accounts/) をクラスタ側で削除して失効させる。既定は `kube-system` の `ansible-token`。ほかの認証情報の発行や権限の追加も調べる。原因を解消してから `vault/k3s/api.yml` の `vault_k3s_api_token` を外し、上記の `k3s_token.yml` で再発行する。旧トークンが無効で新しい認証だけが通ることを確認する。
- **サーバーの参加トークン**は [k3s の復元にも必要](https://docs.k3s.io/cli/token)。該当する世代のバックアップと元の鍵を保全し、稼働版の交換手順、全サーバーの `token-file` の更新と再起動順を確認する。`k3s_cluster_token.yml` は稼働中の値を転記するツールで、トークンを失効させる機能はない。

## k3s_app_remove.yml

- 使わなくなったアプリを、クラスタから取り除く。Helm のリリースを消し、namespace ごと消す。**ボリュームのデータも消える。**
- 取り違えを防ぐため、消す namespace の名前を `k3s_app_remove_confirm` にも渡す。クラスタ自体の namespace(`kube-system` など)と、ほかのアプリが頼る基盤(MetalLB、cert-manager、Longhorn、CloudNativePG、Authentik とその PostgreSQL)は消せない。
- リリース名が namespace と違うときは、`-e k3s_app_remove_release=<名前>` を付ける。リリースが見つからないときは止まる(リリースを消したあとの残りを消すときは `-e k3s_app_remove_no_release=true`)。
- 専用の DB(PostgreSQL)を持つアプリは、DB の namespace(`<アプリの namespace>-db`)も、この playbook で別に消す。
- 消すのはクラスタの中だけ。ロール・playbook・vault・インベントリのホスト名・Authentik の OIDC クライアントは、別に取り除く。
