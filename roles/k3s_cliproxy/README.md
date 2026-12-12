# k3s_cliproxy

CLIProxyAPI(Codex・Claude Code などの CLI の OAuth の認証情報を、OpenAI・Claude・Gemini 互換の API として出すプロキシ)を k3s に置く。管理画面(Management Center)だけを、`https://<cliproxy_host>/management.html` で、Authentik の認証プロキシを通して LAN に公開する。API はクラスタ内からだけ使う。設計は [docs/design/k3s.md](../../docs/design/k3s.md)。

## 使い方

`playbooks/k3s/cliproxy.yml` から使う([playbooks/k3s/README.md](../../playbooks/k3s/README.md))。変数の一覧は `ansible-doc -t role k3s_cliproxy` と `defaults/main.yml`。

前提:

- Longhorn が入っている(設定と認証情報のボリューム)。
- 管理画面を開くには、Authentik の認証プロキシ(`playbooks/k3s/authentik.yml` の `authentik_proxy_apps` の `cliproxy`)と、グループ `admins` の所属が要る。

ロール同梱のローカル Helm チャート(`files/chart`)で PVC・Deployment・Service を管理し、Ingress と NetworkPolicy は `k3s` ロールが置く。

## 管理画面

1. `https://<cliproxy_host>/management.html` を開くと、Authentik のログインに送られる(グループ `admins` のメンバーだけが通る)。
2. 続いて管理画面が管理キーを求める。管理キーは `vault_cliproxy_management_password`(`ansible-vault view vault/cliproxy/service.yml`)。
3. プロバイダーの OAuth のログインは、管理画面から始める。プロバイダーはブラウザを `localhost` のコールバックへ戻すため、そのページは開けない。アドレスバーの URL を管理画面に貼り付けて完了する。

Authentik が使えないときは、k3s01 に SSH で入り、`sudo k3s kubectl port-forward -n cliproxy svc/cliproxy 8317:8317` を実行する。開発マシンから `ssh -L 8317:localhost:8317` でつなぎ、`http://localhost:8317/management.html` を開く(kubeconfig を開発マシンに置かないため)。

## API

- API は、クラスタ内の Service(`http://cliproxy.cliproxy.svc.cluster.local:8317/v1`。OpenAI 互換)からだけ使う。LAN のクライアントは、LiteLLM を経由して使う。
- LAN の Ingress は `/management.html`、[管理 API](https://github.com/router-for-me/CLIProxyAPI/blob/main/docs/management-api-v8.md)(`/v8/management` と互換用の `/v0/management`)、認証用の `/outpost.goauthentik.io` に限る。すべて認証プロキシを通す。更新後は管理画面の再ログインと、推論 API への経路がないことを確認する。
- Pod が受ける通信は、同じ namespace、Traefik、インベントリの `helm_network_policies` の `cliproxy` に挙げた namespace(LiteLLM)に絞る。
- クライアントは、API キー(初期値は `vault_cliproxy_api_keys`)で認証する。

## プラグイン

プラグインは有効にしてある(設定の初期値の `plugins.enabled`)。管理画面から、公式ストア(第三者の作者のものを含む)のプラグインを入れる。入れたプラグインは、Longhorn のボリュームの `/CLIProxyAPI/plugins` に残る。どのプラグインを入れ、有効にするかは、設定ファイルに残る(状態)。

プラグインは CLIProxyAPI のプロセスの中で動き、プロバイダーの認証情報・管理キーに触れられる。入れる前に、作者とリポジトリを確かめる。

## Antigravity CLI (`agy`)

- `cliproxy_agy_enabled: true` のとき、Debian ベース(`curl` 付き)の `initContainer` が、作業ディレクトリ(`/work/agy-workdir`)を用意し、PVC 内に `/root/.local/bin/agy` が無い場合だけ公式のインストールスクリプト(`cliproxy_agy_install_url`)で `agy` を導入する。スクリプトの取得・実行・実行ファイルの確認のどれかに失敗すると初期化を中断する。
- `cliproxy` コンテナでは `/root/.local/bin` を `PATH` の先頭に加え、`/root/.local/bin`(バイナリ)・`/root/.gemini`(既定の設定と認証)・`/root/.agy-accounts`(`cliproxy-antigravity` の複数アカウントのホーム)・`/root/.config`(プラグインのユーザー設定と署名鍵)を Longhorn のボリュームに保持する。
- `cliproxy-antigravity` プラグインの `workdir` には、設定ファイルやプラグインのある `/CLIProxyAPI` を避け、空の作業ディレクトリ(`/work/agy-workdir`)を指定する(`dangerously_skip_permissions` は `false` のままにする)。

## 注意

- 設定ファイル・認証情報(プロバイダーの OAuth のトークン)・入れたプラグイン・Antigravity CLI(`agy`)は、Longhorn のボリューム(`cliproxy_storage_size`)に置く(状態。Longhorn のバックアップで守り、`helm.sh/resource-policy: keep` を付ける)。コンテナ内のパスは、公式の `/CLIProxyAPI/config.yaml`・`/root/.cli-proxy-api`・`/CLIProxyAPI/plugins`・`/root/.config`・`/root/.local/bin`・`/root/.gemini`・`/root/.agy-accounts` を使う。設定は PVC 内の `config/config.yaml` を `subPath` でマウントする。
- 設定の初期値(`vault_cliproxy_api_keys`、`cliproxy_trusted_proxies`、`routing` の `round-robin`・`session-affinity`・`request-retry` など)は、設定ファイルが無いとき(最初の起動)だけ使われる。以降は、管理画面で変えた内容が残り、Ansible は上書きしない。vault の API キーを変えても、動いている設定には効かない(管理画面で変える)。
- プロバイダー・アカウント間の負荷分散、会話単位のセッション固定(`session-affinity`)、リトライ、フェイルオーバーは CLIProxyAPI 側で担う。複数プロバイダーを束ねるモデルのエイリアス(`oauth-model-alias`)や予備アカウントの優先度(`priority`)は管理画面または管理 API で設定する(状態)。
- 管理画面のファイル(`management.html`)は、CLIProxyAPI が起動後に GitHub の最新のリリースから取得する。CLIProxyAPI は取得先を最新のリリースに固定しているため、バージョンを固定できない。
- ログと管理画面のファイルは、作業用のディレクトリ(`cliproxy_work_size`)に置き、Pod を作り直すと消える。
- 管理キーは、5回間違えると、その送信元 IP から30分間使えなくなる。
