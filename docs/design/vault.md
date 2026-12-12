# Vault の分割と参照範囲

## 決定事項

オーナーの判断で、既存の共通パスワードと変数名を維持し、保存先を `vault/<サービス>/<用途>.yml` に統一した。playbook は必要なファイルを `vars_files` に列挙する。更新ツールは対象のファイルだけを個別に読み書きする。ディレクトリの一括読み込みや同一変数の複製は行わない。[ファイルと参照元の一覧](../../vault/README.md)と[規約](../conventions.md)も参照する。

分割の目的は、各 playbook が扱う秘密を減らすこと。パスワードを持つ [Hermes](hermes.md) などの管理者は全ファイルを復号できる。今回の移行では資格情報の値も権限も変更していない。

## 用途の境界

| 保存先 | 読み書きの範囲 |
| --- | --- |
| `service.yml` | サービスの DB、署名・暗号化用の鍵、管理者の認証、サービスが使う API キーなど。Home Assistant の長期トークンもここに残すため、comu は同ファイルの管理者パスワードも読み込める。 |
| `oidc.yml` | OIDC クライアントのシークレット。Authentik が他のアプリから読むのはこの用途だけ。Gravitee の接続先は Gravitee AM であり、Authentik が読むのは AM 側のファイルだけ。 |
| `authentik/google.yml` | Google でのログインに使う OAuth クライアント。 |
| `k3s/api.yml` | クラスタ操作用のトークンと CA 証明書。`k3s_token.yml` が保存する。 |
| `k3s/cluster.yml` | サーバーの参加トークン。`k3s_cluster_token.yml` が保存する。 |
| `cloudflare/dns.yml` | cert-manager の DNS 用トークン。Tunnel のトークンは `cloudflared/service.yml` に置く。 |
| `litellm/keys.yml` | 仮想キーのハッシュ、保存できたキー本体、非公開の設定、処理中の操作。公開設定は [inventory](../../inventory/group_vars/litellm.yml) に置く。 |
| Nextcloud、OPNsense、Proxmox、LiteLLM の `api.yml` | MCP に登録した資格情報などの控え。playbook は読み込まない。Proxmox の VM 作成用トークンは `proxmox/service.yml` に分ける。 |

## 配置を変更するときの確認

暗号文のまま移せるファイルはそのまま移す。分割対象だけメモリ上で復号・再暗号化し、移行前後で変数名、型、値、重複の有無を秘密を出力せずに照合する。読み書きするパスと文書を一緒に更新する。旧パスの参照が残っていないことと、移行先にも Git の `-text -diff -merge` が効いていることを確認する。

## 未決

- LiteLLM の利用サービスへのキー配布の自動化。発行・利用停止・再開・ローテーションは明示的な操作に分離し、秘密は API 更新より前に台帳へ保存する。既存キーのハッシュからキー本体は復元できない。Gravitee の利用者向けキーはポータル発行を保つ([k3s 設計](k3s.md))。
- 上流プロバイダーの秘密を Ansible へ取り込む範囲。OAuth の認証状態とDB全体は、この整理だけで再現できない。
