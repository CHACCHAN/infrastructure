# k3s_litellm

LiteLLM Proxy(LLM API のゲートウェイ)を Helm で入れる。設計は [docs/design/k3s.md](../../docs/design/k3s.md)。

## 使い方

`playbooks/k3s/litellm.yml` から使う([playbooks/k3s/README.md](../../playbooks/k3s/README.md))。変数の一覧は `ansible-doc -t role k3s_litellm` と `defaults/main.yml`。

前提: CloudNativePG のオペレーターが入っている(`playbooks/k3s/cnpg.yml`)。専用の PostgreSQL(namespace `litellm-db`)は、このロールが [k3s_postgresql](../k3s_postgresql/README.md) で作る。

モデルの追加とプロバイダーの認証情報の登録は、管理画面(`https://<litellm_host>/ui`。Authentik の SSO でログインする)で登録する。プロバイダー分散・セッション固定・リトライ・フェイルオーバーは CLIProxyAPI が担い、LiteLLM はモデルごとに CLIProxyAPI の統一モデル名を1対1でつなぐパイプ(認証・仮想キー・利用履歴)として運用する(`num_retries: 0`・`disable_cooldowns: true`)。宣言で持ちたいモデルは、`litellm_models`(プロキシの `model_list`)と `vault_litellm_provider_keys`(環境変数名をキーにした辞書)でも足せる。

## OPNsense の状態を MCP で確認する

`playbooks/k3s/litellm.yml` は、ファームウェア情報・インターフェース統計・ファイアウォール統計を取得する OpenAPI 定義を Pod の `/app/opnsense-mcp/openapi.json` に置く。LiteLLM の管理画面で、OPNsense の管理 URL とこのパスを使って `opnsense` を登録する。認証は OPNsense の `API` ユーザーが発行したキーとシークレットによる Basic 認証にする。MCP サーバー `opnsense` を HermesAgent の既存の仮想キーに許可する。

## Proxmox VE の状態を MCP で確認する

`playbooks/k3s/litellm.yml` は、バージョン・クラスタの状態・リソース一覧・最近のタスク・ノードの状態・VM の一覧と状態・ストレージを取得する OpenAPI 定義を Pod の `/app/proxmox-mcp/openapi.json` に置く。LiteLLM の管理画面で、Proxmox の管理 URL(`https://pve01.<lab_domain>`)とこのパスを使って `proxmox` を登録する。認証は、Proxmox の `API@authentik` が発行した API トークン(権限を分離せず、`API@authentik` と同じ `/` の `Administrator` を持つ)を、固定のヘッダー `Authorization: PVEAPIToken=<トークン ID>=<シークレット>` で送る。トークンの控えは `vault/proxmox_api.yml`。MCP サーバー `proxmox` を HermesAgent の既存の仮想キーに許可する。

## LiteLLM を MCP で管理する

`playbooks/k3s/litellm.yml` は、LiteLLM 自身の管理 API のうち、MCP サーバーの一覧・詳細・状態・操作の一覧・追加・変更・削除と、仮想キーの一覧・詳細・MCP の許可の変更の OpenAPI 定義を、Pod の `/app/litellm-mcp/openapi.json` に置く(`files/litellm-mcp.openapi.json`)。操作を足すときは、この定義に足して適用し、MCP サーバー `litellm` を保存し直して定義を読み直させる。

LiteLLM の管理画面で、URL をクラスタ内の Service(`http://litellm.litellm.svc.cluster.local:4000`)、定義をこのパスにして `litellm` を登録する。認証は、管理者(`proxy_admin`)の専用ユーザー `litellm-mcp` の仮想キー(`LiteLLMAdminMCP`。モデルは使わせない `no-default-models`)を、固定のヘッダー `Authorization: Bearer <キー>` で送る。ユーザーの ID は、SSO で入るユーザーの ID(Authentik のユーザー名)と重ならない名前にする。キーの控えは `vault/litellm_api.yml`。MCP サーバー `litellm` を HermesAgent の既存の仮想キーに許可する。

キーが漏れたときは、管理画面で `LiteLLMAdminMCP` を止め、`litellm-mcp` の新しいキーを作って、`litellm` の固定のヘッダーと vault の控えを差し替える。

## 注意

- `litellm_values.proxy_config.litellm_settings.drop_params` を有効にし、接続先モデルが対応しないパラメーターを除外する。この基盤設定とチャートの版は `playbooks/k3s/litellm.yml` で適用する。管理 API 用の `litellm_manage.yml` では適用しない。

- 管理画面は Authentik の SSO でログインする。グループ `litellm_admin_groups`(既定は `admins`)のどれかのユーザーが管理者(`proxy_admin`)になる。管理画面を使えるユーザーを管理者だけに絞るのは、Authentik の画面で、LiteLLM のアプリケーションにそのグループを結びつけて行う。
- 緊急用の管理者(`litellm_ui_username`、パスワードは `vault_litellm_ui_password`)は、`https://<litellm_host>/fallback/login` からパスワードでログインする。
- Pod が受ける通信は、同じ namespace、Traefik、インベントリの `helm_network_policies` の `litellm` に挙げた namespace(OpenWebUI)に絞る。OpenWebUI からは、クラスタ内の Service(`http://litellm.<namespace>.svc.cluster.local:4000`)へ直接つなげる。
- マスターキー(`vault_litellm_master_key`)は API の鍵で、管理画面のログインには使えない。
- 管理画面で登録したモデル・認証情報・仮想キーは DB に保存される(状態)。仮想キーの設定だけは、下記の専用 playbook で管理する。
- 認証情報は `vault_litellm_salt_key` で暗号化される。モデルを登録したあとにこのキーを変えると、登録済みの認証情報が読めなくなる。

## 管理 API で仮想キーの設定を管理する

[inventory/group_vars/litellm.yml](../../inventory/group_vars/litellm.yml)の `litellm_managed_keys` で、既存の仮想キーの論理名と利用範囲(許可モデル・予算・レート制限など)を宣言する。キーのハッシュ・発行時に保存したキー本体・非公開のメタデータは [vault/litellm_keys.yml](../../vault/litellm_keys.yml) に暗号化して保管する。公開設定と非公開設定に同じ項目を重複して宣言すると停止する。既存キーの本体はハッシュから復元できない。

```sh
ansible-playbook playbooks/k3s/litellm_manage.yml --check --diff 2>&1 | cat
ansible-playbook playbooks/k3s/litellm_manage.yml 2>&1 | cat
```

変更対象の件数と、キーの論理名・変更する項目名を確認できる。設定値・キー本体・ハッシュは表示しない。更新するのは宣言した項目だけで、未指定の設定と使用量・期限は保つ。宣言した設定を画面で変えても、次の適用で inventory の値に戻る。キーの発行・削除・利用停止・再発行は、この通常適用では行わない。管理対象から外しても削除しない。対象が見つからない、設定に `null` がある、キーの操作が処理中の場合は停止する。

処理は管理 API の読み取り → 差分計算 → 部分更新 → 再取得・確認。`--check` は読み取りと計算だけを行う。通常適用は冪等で、差分がなければ `changed=0`。変数は `defaults/main.yml` と `meta/argument_specs.yml` の `manage` を参照する。

## キーの発行・利用停止・ローテーション

`playbooks/utils/litellm_key.yml` を通常の適用とは別に実行する。対象の論理名と操作を指定し、実行前に確認値を「論理名/操作」の形で渡す。

```sh
ansible-playbook playbooks/utils/litellm_key.yml --check -e litellm_key_name=gravitee -e litellm_key_action=block 2>&1 | cat
ansible-playbook playbooks/utils/litellm_key.yml -e litellm_key_name=gravitee -e litellm_key_action=block -e litellm_key_confirm=gravitee/block 2>&1 | cat
```

操作は `create`(発行)、`block`(利用停止)、`unblock`(再開)、`rotate`(新キーの準備)、`retire`(配布済みの旧キー停止)。新規発行する場合は、先に inventory へキーの論理名・表示名・許可モデルなどを宣言する。発行するキーは LLM 呼び出し用にし、空の許可モデル一覧は全モデルを許可する LiteLLM の仕様に従う。新規発行時は宣言した表示名をそのまま使い、ローテーション時の新キーの表示名には世代ごとのサフィックスを付け、旧キーと新キーの表示名が重複しないようにする。既存の登録があれば `create` は再発行しない。停止・再開も状態が同じなら何もしない。`rotate` は新しいキーを別に発行して台帳の現行キーにし、旧キーを配布完了まで残す。旧キーの停止が終わるまで、次のローテーションは拒否する。配布後に同じ論理名で `retire` を実行し、旧キーを停止する。これらは通常の反復適用とは別の操作にする。

発行・交換の秘密は、API 操作前に台帳へ暗号化して保存する。通信失敗や最後の保存失敗では処理中の秘密が残り、同じ論理名・操作で再実行すると同じ秘密で回復する。処理中の操作を別の操作で上書きしない。処理中の台帳を通常適用が使おうとした場合は停止する。台帳の排他ロックが残った場合は、ほかの実行が動いていないことを確認してから `<台帳ファイル>.lock` を取り除く。

キー本体は `ansible-vault edit vault/litellm_keys.yml` で確認し、利用サービスへ手動で配布する。新キーへ利用サービスの設定を更新してから、確認値を `gravitee/retire` として `retire` を実行する。旧キーはその操作まで使える。新キーは別キーとして利用量と予算が数えられるため、切り替え中の利用と予算は両方を確認する。Enterprise 専用の再発行 API は使わない。配布の自動化は行わない。削除 API は使わず、利用停止では履歴と台帳を保つ。チェックモードではキーの生成・ファイル保存・API 更新を行わない。
