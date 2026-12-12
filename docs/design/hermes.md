# Hermes Agent 設計

Hermes Agent と、このリポジトリとの境界。ネットワークは [network.md](network.md)、クラスタ内アプリとの接続は [k3s.md](k3s.md)。

## 決定済み

### 置き場所と Ansible が持つ範囲

- Hermes Agent は、開発専用機(ubuntu-dev `172.16.11.1`)の専用のユーザーで動かす(オーナーの決定)。Hermes 用の VM は置かない。
- Ansible が持つのは、Hermes の認証の定義と存在の定義だけ([k3s.md](k3s.md) の「再現性の範囲」)。
  - 認証の定義: Authentik の OIDC クライアント `hermes`(`inventory/group_vars/authentik.yml`。シークレットは `vault/hermes/oidc.yml` で決め、Hermes 側の設定にも同じ値を入れる)。
  - 存在の定義: 管理画面の入口 `hermes.<lab_domain>`(開発専用機の9120番。k3s の Traefik の `k3s_lan_proxy`。Cloudflare Tunnel には載せない)。開発専用機はインベントリに無いため、`lan_proxy_extra_services` に IP を直接書く。
  - 秘密の控え: LiteLLM が Nextcloud・OPNsense・Proxmox へ接続する `API` の資格情報(`vault/nextcloud/api.yml`・`vault/opnsense/api.yml`・`vault/proxmox/api.yml`。どの playbook も読まない)。
- 開発専用機の OS、Hermes の導入・本体・版、モデル、チャネル、常駐、スキル、メモリ、管理画面の設定は、Ansible では管理しない(Hermes と開発専用機の側の状態)。
- 組織同士の関係(やり取りの方式、互いをどこまで信用するか、相互の監視)は、Hermes が自分で設計する。Ansible と、このリポジトリの設計では決めない。

### 管理画面

- ログインは Hermes 側の OIDC。Hermes のコールバックのパスは Hermes の側で決まるため、Authentik は `https://hermes.<lab_domain>/` の下のパスをすべて許可する(正規表現)。パスが決まったら、完全一致に絞る。リフレッシュトークンを使うため、`hermes` クライアントでは `offline_access` スコープと `refresh_token` グラントを有効にする(有効期限とローテーションのしきい値は Authentik の既定のまま)。
- 必要な通信は、k3s の全ノード(VLAN12)から `172.16.11.1:9120` と、開発専用機から Authentik(`172.16.12.5:443`)。開発専用機の ufw で、k3s の全ノード(`172.16.12.1`〜`.3`)から 9120番だけを通す(開発専用機の側の状態)。
- Hermes は k3s のアプリではないため、[k3s.md](k3s.md) の緊急用のユーザーの規則の対象外。ログインの方法は Hermes 側の状態。

### 権限と秘密

- インフラを操作させる Hermes には、このリポジトリの複製と vault のパスワードを置く(オーナーの決定。Proxmox・OPNsense・k3s も Hermes に管理させるため)。開発専用機は、ラボの秘密情報をすべて読めるものとして扱う。

### LiteLLM の MCP を通した接続

- Hermes Agent は、Authentik のユーザーを持たない(オーナーの決定)。Nextcloud・OPNsense・Proxmox は、LiteLLM の MCP から使う。LiteLLM へは、仮想キー `HermesAgent`(`inventory/group_vars/litellm.yml` の `hermes`)で接続する。
- LiteLLM から Nextcloud・OPNsense・Proxmox へは、専用のユーザー `API` の資格情報で接続する。`API` は Authentik のユーザーで、ほかの人と同じく SSO で Nextcloud・OPNsense・Proxmox のユーザーになる(Nextcloud のユーザー ID は `user_oidc` が作るハッシュ、Proxmox では `API@authentik`)。グループには入れず、Nextcloud・OPNsense・Proxmox のアプリケーションに直接結びつける(状態。Ansible では管理しない)。Authentik のログインのパスワードと TOTP の種は `vault/opnsense/api.yml` に置く。
- MCP サーバーの登録(`nextcloud`・`opnsense`・`proxmox`・`litellm`・`k3s`)、資格情報、仮想キーへの許可と、使えるツールの絞り込みは、LiteLLM の状態(管理画面・管理 API)。
- Nextcloud へは、`API` のアプリパスワードでの Basic 認証にする(Nextcloud はクライアントにアプリパスワードだけを許す。[k3s.md](k3s.md))。`<Nextcloud のユーザー ID>:<アプリパスワード>` を LiteLLM の MCP サーバー `nextcloud` に入れ、控えは `vault/nextcloud/api.yml` に置く。漏れたときは、アプリパスワードを取り消して作り直し、LiteLLM の資格情報を差し替える。
- MCP for Cloud の権限は、`API` に直接付ける(オーナーの判断。[k3s.md](k3s.md) の「権限はグループに付ける」の例外)。読み取りに加えて、作成・編集・移動・削除・共有・公開リンク・Talk の会話の作成と、サーバーのログの読み取りを許す。Nextcloud の中での権限は普通のユーザーと同じで、使わせるもの(Deck のボード、カレンダー、フォルダなど)は人が `API` に共有する。
- OPNsense の状態確認は、LiteLLM の MCP サーバー `opnsense` から行う。OPNsense へは `API` の API キーで接続する(控えは `vault/opnsense/api.yml`。[LiteLLM ロールの README](../../roles/k3s_litellm/README.md#opnsense-の状態を-mcp-で確認する))。
- Proxmox の状態確認は、LiteLLM の MCP サーバー `proxmox` から行う。Proxmox へは `API@authentik` の API トークンで接続する。トークンは権限を分離せず、`API@authentik` と同じ権限(`/` の `Administrator`)を持つ(オーナーの判断。Hermes に緊急対応も任せるため)。トークンが漏れると Proxmox のすべてを操作できるため、控えは vault だけに置く。LiteLLM に登録した操作は状態確認だけで、緊急対応の操作は登録していない。控えは `vault/proxmox/api.yml`([LiteLLM ロールの README](../../roles/k3s_litellm/README.md#proxmox-ve-の状態を-mcp-で確認する))。
- LiteLLM 自身の管理は、LiteLLM の MCP サーバー `litellm` から行う。MCP サーバーの一覧・追加・変更・削除と、仮想キーへの MCP の許可の変更を登録し、必要に応じて操作を足す(オーナーの判断)。LiteLLM の管理 API へは、管理者(`proxy_admin`)の専用ユーザー `litellm-mcp` の仮想キーで接続する(オーナーの判断。控えは `vault/litellm/api.yml`。[LiteLLM ロールの README](../../roles/k3s_litellm/README.md#litellm-を-mcp-で管理する))。管理者の権限は、登録した操作に限られない。Hermes は自分の仮想キーの制限(Nextcloud の操作の絞り込みなど)を外せ、MCP サーバーに登録した秘密(Proxmox のトークン、OPNsense の API キー、Nextcloud のアプリパスワード)を読め、stdio の MCP サーバーを作って LiteLLM の Pod の中でコマンドを動かせる(DB のパスワード・`LITELLM_SALT_KEY`・マスターキーに届く)。オーナーはこれを受け入れて管理者にした。
- k3s クラスタの操作(Pod の追加・削除を含む操作全般)は、LiteLLM の MCP サーバー `k3s` から行う。クラスタ内の `kubernetes-mcp` namespace で動く Kubernetes MCP Server(`http://kubernetes-mcp.kubernetes-mcp.svc.cluster.local:8080/mcp`、Streamable HTTP)へ認証なしで接続し、受信元は NetworkPolicy で `litellm` namespace に絞る([k3s_kubernetes_mcp の README](../../roles/k3s_kubernetes_mcp/README.md))。Pod の ServiceAccount には `cluster-admin` を付与しており、Secret の読み取りやクラスタ基盤の変更も含め全リソースに届く(オーナーの判断)。MCP サーバー `k3s` は `HermesAgent` の仮想キーに許可する。
- ユーザー・アプリパスワード・MCP for Cloud の導入と権限は Nextcloud の状態、ユーザーと API キーは OPNsense の状態、ユーザー・権限・API トークンは Proxmox の状態で、Ansible では管理しない。

## 確認が要る事項

- Hermes の管理画面のログイン(OIDC)が有効になっていること。プロキシは認証を掛けないため、管理画面が認証なしで動くと、`hermes.<lab_domain>` から LAN にそのまま出る。

## 未決

- Hermes に Proxmox・OPNsense・k3s を管理させるときの、権限の細かさ(API トークンの権限の範囲、OPNsense の管理者のユーザーを分けるか)。管理させることは決まっている。
- vault のパスワードを持つ Hermes(開発専用機)が乗っ取られたときの影響を、どこで抑えるか(VLAN 間の FW、監査のログ)。
- 開発専用機の上の Hermes の隔離。VM の境界が無く、`docker` グループに入れると開発専用機の root と同じことができ、同じマシンのほかのユーザーの環境(SSH 鍵を含む)に届く。
- LLM の接続先(LiteLLM。[k3s.md](k3s.md))の仮想キーと予算を、Hermes ごとに分けるか。
- Hermes の状態(開発専用機のホーム)の保護。

## 管理作業の監査と資格情報の失効

管理権限は維持する。管理者が作業の前後に [LiteLLM の運用手順](../../roles/k3s_litellm/README.md#hermes-の操作を確認する)で対象と結果を確認する。Hermes が変更できる申告やログだけに頼らず、接続先ごとの記録と突き合わせる。監査用の記録には秘密値を含めない。

開発専用機や Vault の鍵まで漏れた可能性がある場合は、Hermes の仮想キーだけを止めても不十分になる。管理端末を分け、接続先で失効させてから資格情報を更新する。自動監視と通知は行わない。
