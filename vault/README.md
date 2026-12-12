# vault

Ansible Vault で暗号化した秘密情報。規則は [docs/conventions.md](../docs/conventions.md) の「秘密情報」。**平文の秘密を、チャット・ログ・コミットに出さない。**

## ファイル

| ファイル | 変数 | 使う playbook |
| --- | --- | --- |
| `authentik/google.yml` | `vault_authentik_google_client_id`・`vault_authentik_google_client_secret`(Google でのログインに使う OAuth クライアントの client_id と client_secret) | `playbooks/k3s/authentik.yml` |
| `authentik/service.yml` | `vault_authentik_secret_key`、`vault_authentik_db_password`(専用の PostgreSQL の、DB の所有者のロールのパスワード)、`vault_authentik_bootstrap_password`(緊急用の `akadmin`)、`vault_authentik_bootstrap_token` | `playbooks/k3s/authentik.yml` |
| `cliproxy/service.yml` | `vault_cliproxy_management_password`(管理画面と管理 API の管理キー)、`vault_cliproxy_api_keys`(API のクライアントの鍵の初期値。設定ファイルが無いときだけ使われる) | `playbooks/k3s/cliproxy.yml` |
| `cloudflare/dns.yml` | `vault_cloudflare_api_token`(対象ゾーンの DNS の編集とゾーンの読み取りだけを許可した API トークン) | `playbooks/k3s/cert_manager.yml` |
| `cloudflared/service.yml` | `vault_cloudflared_tunnel_token`(Cloudflare の画面で作った Tunnel のトークン) | `playbooks/k3s/cloudflared.yml` |
| `comu/oidc.yml` | `vault_comu_oidc_client_secret`(自作の comu の OIDC クライアントのシークレット) | `playbooks/k3s/comu.yml`、`authentik.yml` |
| `comu/service.yml` | `vault_comu_db_password`(専用の PostgreSQL の、DB の所有者のロールのパスワード)、`vault_comu_llm_api_key`(LiteLLM 仮想キー `comu` の本体) | `playbooks/k3s/comu.yml` |
| `gravitee/oidc.yml` | `vault_gravitee_oidc_client_secret`(AM のアプリケーション `gravitee` のシークレット。AM の画面にも同じ値を入れる) | `playbooks/k3s/gravitee.yml` |
| `gravitee/service.yml` | `vault_gravitee_db_password`(専用の PostgreSQL の、DB の所有者のロールのパスワード)、`vault_gravitee_admin_password`(緊急用の `admin`)、`vault_gravitee_jwt_secret`(ログインの Cookie の JWT の署名鍵)、`vault_gravitee_properties_encryption_secret`(API の暗号化したプロパティの鍵。英数字32文字。プロパティを置いたあとは変えない)、`vault_gravitee_user_reference_secret`(ユーザーの参照を作る鍵。英数字32文字) | `playbooks/k3s/gravitee.yml` |
| `gravitee_am/oidc.yml` | `vault_gravitee_am_oidc_client_secret`(Authentik の OIDC クライアント `gravitee-am` のシークレット。AM の画面にも同じ値を入れる) | `playbooks/k3s/authentik.yml` |
| `gravitee_am/service.yml` | `vault_gravitee_am_db_password`(専用の PostgreSQL の、DB の所有者のロールのパスワード)、`vault_gravitee_am_admin_password`(管理画面の `admin`。緊急用を兼ねる)、`vault_gravitee_am_jwt_secret`(AM が発行する JWT の署名鍵)、`vault_gravitee_am_csrf_secret`(ゲートウェイの CSRF トークンの署名鍵)、`vault_gravitee_am_technical_password`(Pod の中だけで開く技術 API の `admin`)、`vault_gravitee_am_certificate_key_password`・`vault_gravitee_am_certificate_store_password`(ドメインの既定の証明書の鍵とキーストア。ドメインを作ったあとは変えない) | `playbooks/k3s/gravitee_am.yml` |
| `hermes/oidc.yml` | `vault_hermes_oidc_client_secret`(Hermes の管理画面の OIDC クライアントのシークレット。Hermes 側の設定にも同じ値を入れる) | `playbooks/k3s/authentik.yml` |
| `home_assistant/oidc.yml` | `vault_home_assistant_oidc_client_secret`(Home Assistant の OIDC クライアントのシークレット。hass-oidc-auth の設定にも同じ値を入れる) | `playbooks/k3s/authentik.yml` |
| `home_assistant/service.yml` | `vault_home_assistant_admin_password`(緊急用の `admin`。最初の適用で作る)、`vault_home_assistant_api_token`(API を使う長期のアクセストークン。OIDC のユーザーが Home Assistant の画面で発行し、`ansible-vault edit` で控える。comu の api にも渡す) | `playbooks/k3s/home_assistant.yml`、`comu.yml` |
| `k3s/api.yml` | `vault_k3s_api_token`(ServiceAccount のトークン)、`vault_k3s_ca_cert`(API の認証局の証明書) | `playbooks/k3s/` のクラスタ操作、`playbooks/utils/k3s_app_remove.yml`(保存は `playbooks/utils/k3s_token.yml`) |
| `k3s/cluster.yml` | `vault_k3s_cluster_token`(サーバーの参加に使うクラスタのトークン) | `playbooks/vm/k3s.yml`(保存は `playbooks/utils/k3s_cluster_token.yml`) |
| `litellm/api.yml` | `vault_litellm_api_user_id`・`vault_litellm_api_key`(LiteLLM の管理者(`proxy_admin`)の専用ユーザー `litellm-mcp` の仮想キー。LiteLLM の MCP サーバー `litellm` に登録した値。仮想キーの台帳(`litellm/keys.yml`)の外で作った例外) | なし(控え。[roles/k3s_litellm](../roles/k3s_litellm/README.md#litellm-を-mcp-で管理する)) |
| `litellm/keys.yml` | `vault_litellm_key_material`(論理名ごとのハッシュ・保存できたキー本体・非公開の設定・処理中の操作) | `playbooks/k3s/litellm_manage.yml`、`playbooks/utils/litellm_key.yml` |
| `litellm/oidc.yml` | `vault_litellm_oidc_client_secret` | `playbooks/k3s/litellm.yml`、`authentik.yml` |
| `litellm/service.yml` | `vault_litellm_db_password`(専用の PostgreSQL の、DB の所有者のロールのパスワード)、`vault_litellm_master_key`(API の鍵)、`vault_litellm_salt_key`(DB に保存する認証情報の暗号化キー)、`vault_litellm_ui_password`(緊急用の `admin`)、`vault_litellm_provider_keys`(プロバイダーの API キーの辞書) | `playbooks/k3s/litellm.yml`、`playbooks/k3s/litellm_manage.yml`、`playbooks/utils/litellm_key.yml` |
| `livekit/service.yml` | `vault_livekit_api_key`・`vault_livekit_api_secret`(LiveKit の API の鍵の名前と秘密。comu にも同じ組を渡す) | `playbooks/k3s/livekit.yml`、`comu.yml` |
| `nextcloud/api.yml` | `vault_nextcloud_api_user_id`・`vault_nextcloud_api_app_password`(`API` ユーザーの Nextcloud のユーザー ID とアプリパスワード。LiteLLM の MCP サーバー `nextcloud` に登録した値) | なし(控え) |
| `nextcloud/oidc.yml` | `vault_nextcloud_oidc_client_secret`(Nextcloud の OIDC クライアントのシークレット。Nextcloud の画面の `user_oidc` の設定にも同じ値を入れる) | `playbooks/k3s/authentik.yml` |
| `nextcloud/service.yml` | `vault_nextcloud_db_password`(専用の PostgreSQL の、DB の所有者のロールのパスワード)、`vault_nextcloud_admin_password`(緊急用の `admin`) | `playbooks/k3s/nextcloud.yml` |
| `openwebui/oidc.yml` | `vault_openwebui_oidc_client_secret` | `playbooks/k3s/openwebui.yml`、`authentik.yml` |
| `openwebui/service.yml` | `vault_openwebui_db_password`(専用の PostgreSQL の、DB の所有者のロールのパスワード)、`vault_openwebui_secret_key`、`vault_openwebui_admin_password`(緊急用の管理者) | `playbooks/k3s/openwebui.yml` |
| `opnsense/api.yml` | `vault_authentik_opnsense_api_password`・`vault_authentik_opnsense_api_totp_secret`(OPNsense の `API` ユーザーが Authentik でログインするパスワードと TOTP の種)、`vault_opnsense_api_key`・`vault_opnsense_api_secret`(`API` ユーザーの API キー。LiteLLM の MCP サーバー `opnsense` に登録した値) | なし(控え。[roles/k3s_litellm](../roles/k3s_litellm/README.md#opnsense-の状態を-mcp-で確認する)) |
| `opnsense/oidc.yml` | `vault_opnsense_oidc_client_secret`(OPNsense の管理画面の OIDC クライアントのシークレット。OPNsense 側の設定にも同じ値を入れる) | `playbooks/k3s/authentik.yml` |
| `proxmox/api.yml` | `vault_proxmox_api_token_id`・`vault_proxmox_api_token_secret`(`API@authentik` の API トークン。権限を分離せず、`API@authentik` と同じ権限(`/` の `Administrator`)を持つ。LiteLLM の MCP サーバー `proxmox` に登録した値) | なし(控え。[roles/k3s_litellm](../roles/k3s_litellm/README.md#proxmox-ve-の状態を-mcp-で確認する)) |
| `proxmox/oidc.yml` | `vault_proxmox_oidc_client_secret`(Proxmox の OpenID のレルムの OIDC クライアントのシークレット。Proxmox 側の設定にも同じ値を入れる。API トークンを Authentik の playbook に渡さないよう、`proxmox/service.yml` と分ける) | `playbooks/k3s/authentik.yml` |
| `proxmox/service.yml` | `vault_proxmox_token_id`(`user@realm!name` の形)、`vault_proxmox_token_secret` | `playbooks/pve/provision.yml` |
| `ssh/service.yml` | `vault_ssh_private_key`(ラボ専用の SSH 秘密鍵。対の公開鍵は `inventory/group_vars/all/ssh.yml`) | `playbooks/vm/k3s.yml`、`playbooks/utils/k3s_token.yml`、`playbooks/utils/k3s_cluster_token.yml` |
| `touge/oidc.yml` | `vault_touge_oidc_client_secret`(自作の Web ゲーム TOUGE NOCTURNE の OIDC クライアントのシークレット) | `playbooks/k3s/touge.yml`、`authentik.yml` |
| `touge/service.yml` | `vault_touge_db_password`(専用の PostgreSQL の、DB の所有者のロールのパスワード)、`vault_touge_app_key`(Laravel の `APP_KEY`)、`vault_touge_reverb_app_key`・`vault_touge_reverb_app_secret`(Laravel Reverb の鍵)、`vault_touge_llm_api_key`(LiteLLM 仮想キー `touge` の本体) | `playbooks/k3s/touge.yml` |
| `truecommand/service.yml` | `vault_truecommand_admin_password`(TrueCommand の緊急用の `admin`。最初に画面を開いたときに作る) | なし(控え。[roles/k3s_truecommand](../roles/k3s_truecommand/README.md)) |
| `truenas/service.yml` | `vault_truenas_admin_password`(TrueNAS の管理者 `truenas_admin` のパスワード。TrueNAS の画面で同じ値にし、TrueCommand への TrueNAS の登録にも使う) | なし(控え。[roles/k3s_truecommand](../roles/k3s_truecommand/README.md)) |

パスはこのディレクトリからの相対パス。変数名は `vault_<サービス>_<用途>`。

## 緊急用のユーザー

各アプリには、Authentik が使えないときのための、パスワードでログインする管理者を1つずつ残す(設計は [docs/design/k3s.md](../docs/design/k3s.md))。パスワードは機械的に作った 24〜32 文字の英数字で、ここにだけ置く。確認は `ansible-vault view vault/<サービス>/<用途>.yml` で行う。

## 使い方

- 必要な playbook だけが `vars_files` で読み込む。`group_vars` には置かない。
- 編集は `ansible-vault edit vault/<サービス>/<用途>.yml`。パスワードは `ANSIBLE_VAULT_PASSWORD_FILE` が指すファイル。
- パスワードは、開発マシン以外にも控えを持つ。失うと復号できない。
- 競合は、テキストをマージせず、再暗号化で解消する(`.gitattributes` で `-text -diff -merge`)。

## 用途による分離

[Vault の設計](../docs/design/vault.md)に従い、必要なファイルを個別に指定する。共通のパスワードを持つ人は全ファイルを復号できる。別の環境でも、playbook と暗号化ファイルを同じ版に揃えてから使う。

LiteLLM の仮想キーの利用範囲は [inventory/group_vars/litellm.yml](../inventory/group_vars/litellm.yml)、キー本体と識別子は `litellm/keys.yml` で管理する。編集と操作は [LiteLLM の手順](../roles/k3s_litellm/README.md)を参照する。
