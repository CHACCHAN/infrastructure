# k3s 設計

## 決定済み

### ノード

- 3台とも k3s のサーバーで、ワークロードも動かす。k3s01 は pve01、k3s02 は pve02、k3s03 は pve03 に置く。etcd の台数を奇数に保つため、サーバーは3台にする。名前は `k3s01`〜`k3s03`、VMID は `1201`〜`1203`、IP は `172.16.12.1`〜`.3`(VLAN12)。
- 3台とも、仮想CPUは4コア、仮想ディスクは430GiBの1本で、置いたノードの `ssd01` に置く。Longhorn のデータも、このディスクに置く。430GiB は、いちばん小さい pve01 の `ssd01`(447GiB)に、テンプレート(3GiB)と、作り直すときの新しいテンプレートを並べて置ける大きさ([hardware.md](hardware.md))。
- OS は Debian 13 minimal。RAM は12GBで固定し、Proxmox のメモリバルーニングは切る。
- swap は使わない(ZRAM も使わない)。Pod の cgroup は `NoSwap` で swap を使えず、ZRAM が効くのは k3s 本体と OS のデーモンだけで、守りたい Pod に効かないため。メモリの逼迫は、`requests`・`limits` の設計とノードのメモリ量で防ぐ。

### VIP と Ingress

| 用途 | IP | 実装 |
| --- | --- | --- |
| Ingress(HTTP/HTTPS) | `172.16.12.5` | MetalLB(L2) |
| Kubernetes API | `172.16.12.6` | kube-vip |
| LiveKit の映像・音声 | `172.16.12.7` | MetalLB(L2。LiveKit の LoadBalancer だけが使う) |
| Home Assistant のカメラの WebRTC | `172.16.12.8` | MetalLB(L2。Home Assistant の go2rtc の LoadBalancer だけが使う) |

- k3s の `servicelb` は無効にする。Traefik は k3s 内蔵のものを使う。
- Traefik を全ノードに置き(DaemonSet)、`externalTrafficPolicy: Local` にする。VIPを持つノードに必ず Traefik がいて、クライアントの実IPも保たれる(Authentik が、IP ごとにログインの失敗を数えるのに使う)。
- Traefik は、クラスタ内のサービスだけでなく、LAN内のサービス(Proxmox・TrueNAS・PBS の管理UI)へのリバースプロキシも兼ねる。ホスト名のDNSは `172.16.12.5` を指す。例: `pve01.cc-chacchan.com` → Traefik → `172.16.10.1:8006`。
- 管理UIは Cloudflare Tunnel を経由しない。

### ストレージとバックアップ

- Longhorn を使う。通常のPVCは複製数2にする。
- Longhorn の容量は、各 k3s ノードの既存の仮想ディスク(OS と共用の1本)を拡張して増やす。専用のディスクは追加しない。
- Longhorn で使える容量は、約440GiB(3台×430GiB から、Longhorn の既定の予約30%と OS の分を引き、複製数2で割った値)。ディスクは後から広げられるが、縮められない。
- k3s ノードは、VMとしてのバックアップを取らない。コード(Ansible・Helm・マニフェスト)から再構築する。
- Longhorn のすべてのボリューム(PostgreSQL を含む)を、TrueNAS(`truenas01`)の NFS 共有へ毎日1回バックアップし、7世代を保つ(オーナーの判断)。対象は Longhorn の `default` グループで、ボリュームごとに戻せる(アプリごとに分けた PostgreSQL も、ほかのアプリに触れずに戻せる)。PostgreSQL は動いたままのボリュームを写すため、戻したあとは起動時に WAL から復旧する。
- バックアップの通信は VLAN12 → OPNsense → VLAN14 を通る(案A)。OPNsense で、k3s ノードから TrueNAS への NFS(NFSv4、2049/TCP)を通す。同時にバックアップするボリュームは1つにして、ルータを通る帯域を抑える。

- [障害復旧と復元試験](../recovery.md)では、通常の認証経路に依存せず復元できるようにする。日次バックアップの時点はボリューム間で揃わないため、Nextcloud の更新前は書き込みを止めてファイルと DB を対で保存する。

### アプリ

- PostgreSQL は k3s で運用する。CloudNativePG(オペレーターの `cloudnative-pg` と、DB 本体を作る `cluster` の2つのチャート)を使う。PostgreSQL を使うアプリ(Authentik・OpenWebUI・LiteLLM・Nextcloud Hub・Gravitee API Management・Gravitee Access Management・comu・TOUGE NOCTURNE)ごとに専用のクラスタを置き、アプリ同士で共有しない(1つのアプリの DB の障害・更新・削除を、ほかのアプリに及ぼさないため)。インスタンスは1つで、ボリュームは Longhorn(複製数2)に置く。
- 次のアプリを、旧構成から引き継いで k3s で動かす: Authentik、PostgreSQL、OpenWebUI。LiteLLM Proxy・Kubernetes MCP Server・CLIProxyAPI・Nextcloud Hub・Gravitee API Management(APIM)・Gravitee Access Management(AM)・TrueCommand・自作の comu と TOUGE NOCTURNE(朧峠)、comu が使う LiveKit・Home Assistant を足す。すべて Helm のチャートで入れる(CLIProxyAPI は公式チャートが無いため、ロール同梱のローカルチャートを使う)。
- 証明書は cert-manager で自動取得する。
- リモートアクセスの VPN(WireGuard)と DDNS は、ルータ(OPNsense)が担う予定。k3s では動かさない。
- 再現性の範囲:
  - 構成(VM、k3s、Helm のリリース、values、Secret)は、コードから再現する。
  - 設定のコード化は、宣言できるものを宣言する。アプリの OIDC クライアントは、Authentik の Blueprint で宣言する。client_id と client_secret は vault で決め、Authentik と各アプリに同じ値を渡す(Authentik を先に完成させる必要がない)。
  - Ansible が再現するのは、各アプリのデプロイの方法・認証の方法・存在の定義まで。デプロイの方法を持たない対象(クラスタの外のアプリなど)は、認証の方法と存在の定義だけを持つ。認証の方法には、OIDC クライアント・認証プロキシ・各アプリの緊急用の管理者・LiteLLM の仮想キーを含む。
  - 状態(ユーザー、パスワード、チャット、ボード、アプリの中の設定、DB の中身)は、Ansible では管理しない。Longhorn のボリュームに置き、バックアップで守る。
  - アプリの中で足す拡張(Nextcloud のアプリ、CLIProxyAPI のプラグイン)も状態にする。Ansible が再現するのは、素のアプリ(インストール直後の状態)と、ほかの決定のために要る設定まで。
- Authentik は k3s で運用する。旧構成からは移さず、新規に構築する。OIDC クライアント、認証プロキシ、ログインの失敗の制限、MFA の必須化、Google でのログインは Blueprint で宣言し、ユーザー・グループ・グループの所属・アプリケーションを使えるグループの結びつけ・それ以外のフローは手動で設定する。アプリケーションの表示設定(説明・アイコン・表示グループなど)も状態で、画面で設定する。
- Rancher、AWX、Portainer は使わない。k3s の Web UI は置かない(一時的なコンテナは、開発VMの Docker で動かす)。

### k3s の構築

- k3s01 を先に単独で構築する([network.md](network.md) の移行)ため、最初から次のようにする。
  - 組み込み etcd を有効にして(`cluster-init`)、k3s02・k3s03 を後から参加させられるようにする。
  - API の証明書に `172.16.12.6` を含め(`tls-san`)、接続先は最初から API の VIP にする。
  - Longhorn の複製数は、ノードが1台の間は1、2台以上なら2にする(インベントリの `k3s` グループのホスト数から導出する)。
- サーバーの参加: グループ `k3s` の先頭のホスト(k3s01)がクラスタを作り(`cluster-init`)、ほかのホストは API の VIP(`https://172.16.12.6:6443`)へ参加する。
  - クラスタのトークン(サーバーの参加に使う共有の秘密)は、ansible-vault(`vault/k3s/cluster.yml` の `vault_k3s_cluster_token`)に置き、全サーバーが同じ値を使う(`token-file`)。作り直しても同じトークンで再現できる。単発の playbook(`playbooks/utils/k3s_cluster_token.yml`)が、動いているクラスタのトークンを写す(クラスタが無ければ、秘密だけを新しく作る)。
  - 参加するホストは、トークンに含まれる認証局のハッシュで、参加先が本物のクラスタかを確かめる(VLAN12 で API の VIP を名乗られても、トークンを渡さない)。クラスタを作るホストは、秘密の部分だけを使う(認証局が作り直されても使えるため)。
  - 先頭のホストに etcd の DB がないとき、新規作成は明示したホスト名の確認と API の VIP が応答しないことの両方を必要とする。VIP の一時的な不通だけで初期化しない。
  - k3s の設定の変更は、1台ずつ反映する(再起動が重なって etcd の過半数を失わないため)。稼働中のサーバーを再起動する直前に etcd の実際の構成を調べ、残る投票メンバーが過半数あり、すべてが応答することを確かめる。単独運用中は API 停止を伴う。
- k3s 標準の local-storage(local-path)を無効にし、Longhorn を既定の StorageClass にする。ノード内だけに残る PVC が意図せず作られ、別ノードで復帰できなくなるのを防ぐ。
- k3s は stable チャンネルの 1.36 系(`k3s_version`)を使う。リリースからバイナリを取得してチェックサムを検証し、systemd のユニットは Ansible が置く(インストールスクリプトは使わない)。Longhorn が要求する Kubernetes 1.34 以上を満たす。
- API の VIP を持つ kube-vip は、DaemonSet で動かす(ARP、リーダー選出)。マニフェストは k3s の自動適用ディレクトリ(`/var/lib/rancher/k3s/server/manifests/`)に置く。インターフェースはノードの既定経路のものを使う。

## 決定済み: ノードのネットワーク経路(案A)

k3s ノードのVMは、VLAN12 の1NIC(NIC1側の `vmbr`)だけにつなぐ。NIC2 はホスト専用にする。

### 通信の流れ

```text
LAN クライアント
  → ルータ(VLAN間ルーティング)
  → 172.16.12.5(MetalLB が ARP に応答するノード)
  → Traefik
  → ① クラスタ内サービス: Pod へ(別ノードなら flannel の VXLAN)
  → ② LAN内サービス(Proxmox・TrueNAS・PBS): デフォルトルートからルータへ → 実IP

公開アプリ(Cloudflare Tunnel)
  インターネット → Cloudflare → cloudflared Pod(クラスタから外向きに接続)
  → Traefik の Tunnel 専用の入口 → Pod        (172.16.12.5 を通らない)

kubectl・Ansible
  開発VM(VLAN11) → ルータ → 172.16.12.6:6443(kube-vip のリーダーノード)
```

### NICの扱い

| | 案A: VLAN12 のみ(NIC1) | 案B: VLAN12 + ストレージ用 VLAN(NIC1 + NIC2) |
| --- | --- | --- |
| 設定 | インターフェースが1つで単純 | `node-ip`・flannel のインターフェース・`tls-san`・kube-vip/MetalLB のインターフェースを分けて指定する |
| 帯域 | NIC1(1GbE)を Ingress・Longhorn の複製・リビルドで共有する | ノード間通信を、専用の1GbEへ逃がせる |
| 分離 | k3s の VM は NIC2 に触れない(NIC2 はホスト専用) | k3s の VM が NIC2 側のL2に載る。スイッチがVLAN非対応なので、分離はホストの設定だけ |
| Longhorn のバックアップ(→TrueNAS) | VLAN12 → ルータ → 基幹システムの VLAN | NIC2 経由で直接 |

案Aは、複雑さと分離の面で有利。帯域の不足は、実際に計測してから案Bまたは Longhorn の専用ストレージネットワークで補う。

### 確認が要る事項

- ルータ(OPNsense)が、VIP の切り替え時のGratuitous ARP を受け付け、ARPテーブルを更新するか。実機でフェイルオーバーを試す。
- VLAN をまたぐ通信(Ingress、Traefik から LAN内サービスへのプロキシ、Longhorn のバックアップ)は、ルータを通る。OPNsense のルーティング性能とフィルタ設定が、その実効帯域の上限になる。同じ VLAN12 の中のノード間通信(etcd・flannel・Longhorn の複製)は、SWHUB が中継し、ルータを通らない。
- Longhorn のリビルド中の Ingress への影響(同時リビルド数を制限する)。
- ノード停止時に、Longhorn のボリュームを持つ Pod が別ノードで復帰するか、復帰までの時間。Longhorn のノード停止時の Pod 削除ポリシーを設定したうえで、k3s の VM を止めて計測する。

## クラスタ内アプリの管理

クラスタ内アプリ(`k3s` / `k3s_<app>`)を、Helm で管理する方法。

### 決定済み

- アプリは Helm の実リリース(`helm upgrade --install` に相当。`kubernetes.core.helm`)で管理する。MetalLB・Traefik の公開設定・Longhorn など、クラスタに入れるものはすべてこの経路にする。例外は、LAN内サービスへのリバースプロキシ(`k3s_lan_proxy`)で、チャートが無いため、同じ `k3s` ロールからマニフェストだけを適用する。CLIProxyAPI(`k3s_cliproxy`)は公式チャートが無いため、ロール同梱のローカルチャート(`files/chart`)で管理する(オーナーの判断)。
- チャートのバージョンは、ロールの `defaults/main.yml` にだけ書く([conventions.md](../conventions.md))。
- 秘密情報は vault に置き、playbook がロールへ渡す。
- kubeconfig を使わない。プロジェクトの外に機密情報を置かないため。接続先は API の VIP(`https://172.16.12.6:6443`)。
- 接続は、専用の ServiceAccount のトークンで行う。権限は `cluster-admin`(MetalLB や Longhorn が CRD・ClusterRole・namespace を作るため。使うのはオーナー1人)。
- トークンは、最初の1回だけ、k3s01 上の管理用 kubeconfig(`/etc/rancher/k3s/k3s.yaml`)を SSH 越しに使って ServiceAccount と長期トークンの Secret を作り、`vault/k3s/api.yml` に格納する。この単発の作業は `playbooks/utils/` に置く。
- `--check --diff` には helm-diff プラグインを使う(Helm 4 では v3.14.0 以上)。開発コンテナに導入する(`.devcontainer/devcontainer.json`)。
- 共通処理は `k3s` ロールに1つだけ置く(チャート・リリース名・namespace・values を受け取って適用する)。このロールの変数は、`vm_k3s` の `k3s_*` と衝突しないよう `helm_*` にする。各 `k3s_<app>` は、`defaults/main.yml` にチャート・バージョンを、`vars/main.yml` に values の基本値を書く。インベントリでは `<app>_values` で、基本値へ再帰的に合成して上書きする(リソースや `TZ` など)。
- values に入れた秘密値は、Helm のリリース情報(namespace 内の Secret)に残る。秘密値を扱うタスクには `no_log` を付ける。

### 未決

- トークンの更新(ローテーション)の手順。
- CRD の扱い。Helm は、チャートの `crds/` ディレクトリにある CRD を upgrade で更新しない。MetalLB・cert-manager(`crds.enabled`)・CloudNativePG・Longhorn は、CRD をテンプレートで持つため upgrade で更新される(チャートのバージョンを上げる前に、新しい CRD の変更点を確認する)。ほかのチャートを足すときは、どちらの方式か確認する。

## クラスタ内アプリの構成

### 決定済み

- 導入の順序: トークン → MetalLB → cert-manager → Longhorn → CloudNativePG のオペレーター → Authentik → OpenWebUI・LiteLLM・CLIProxyAPI・Nextcloud Hub → AM → AM の画面での設定 → APIM → cloudflared。TrueCommand と Home Assistant は Longhorn と Authentik のあとなら、いつ入れてもよい(Home Assistant は、MetalLB にカメラの WebRTC のプールを足してから)。TOUGE NOCTURNE は Longhorn・CloudNativePG・Authentik・LiteLLM のあとなら、いつ入れてもよい。comu は、LiveKit のあとに入れる(LiveKit は、MetalLB に LiveKit のプールを足してから入れる)。Longhorn の管理 UI と APIM のコンソールは、Authentik を入れるまで開けない(認証プロキシのミドルウェアが無いため)。
- namespace はアプリごとに分ける(`cert-manager`、`longhorn-system`、`cnpg-system`、`authentik`、`gravitee`、`gravitee-am`、`truecommand`、`livekit`、`comu`、`home-assistant`、`touge` など)。アプリ専用の DB(PostgreSQL)は、アプリと別の `<アプリの namespace>-db` に置く(アプリの namespace は Traefik からも受けるため、DB には届かないよう分ける)。
- 証明書:
  - Let's Encrypt と Cloudflare の DNS-01 を使う。ドメインは `lab_domain`(`cc-chacchan.com`、`inventory/group_vars/all/domain.yml`)。ホスト名がインターネットに出ないよう、ワイルドカード1枚(`*.cc-chacchan.com`)にする。
  - 証明書は `kube-system` に置き、Traefik の既定の証明書(`TLSStore` の `default`)にする。各アプリの Ingress は、証明書を個別に持たない。
  - 先に staging の発行者で動作を確認し、本番の発行者に切り替える(`cert_manager_issuer`)。
  - 自己チェックの DNS は、公開リゾルバ(`1.1.1.1`・`1.0.0.1`)を直接指す。ノードに渡す DNS サーバーが未決で、プライベートIPを返す応答の扱いも未決のため。
  - Cloudflare の API トークンは、対象ゾーンの DNS の編集とゾーンの読み取り(cert-manager がゾーンの ID を引くため)だけを許可する。`vault/cloudflare/dns.yml` に置く。ACME の連絡先メールアドレスはインベントリに宣言する(`cert_manager_acme_email`)。
- Longhorn: 複製数は、ノードが1台の間は1、2台以上なら2(CSI・マネージャーの Pod の数は、ノードの数)。ノード停止時の Pod 削除ポリシーと、同時リビルド数の制限(1)を設定する。管理 UI は認証を持たないため、Authentik の認証プロキシを通して公開する(`longhorn`)。
- PostgreSQL: メジャーバージョン17、pgvector を含む CloudNativePG の `standard` イメージ。アプリごとの専用のクラスタ(1インスタンス、ボリューム 5Gi)は、アプリのロールが作る(`k3s_postgresql`)。DB とその所有者のロールを宣言で作り、パスワードはアプリの vault(`vault/<アプリ名>/service.yml`)に置く。スーパーユーザーのアクセスは無効にする。インスタンスが1つの間は PodDisruptionBudget を置かない(ノードの退避を止めないため)。CLIProxyAPI は PostgreSQL を使わない(後述)。
- 公開ホスト名は `<名前>.<lab_domain>` で、インベントリ(`inventory/group_vars/k3s.yml` とサービス別の `litellm.yml`・`authentik.yml`)に宣言する(`auth`・`ai`・`litellm`・`longhorn`・`hermes`・`opnsense`・`cliproxy`・`nextcloud`・`gravitee`・`gravitee-console`・`gravitee-am`・`truenas`・`truecommand`・`comu`・`livekit`・`ha`・`touge`)。TLS は Traefik で終端し、Ingress は Traefik の既定の証明書を使う。
- アプリの DB パスワードなどは `vault/<アプリ名>/service.yml`、OIDC のクライアントシークレットは `vault/<アプリ名>/oidc.yml` に置く([Vault の設計](vault.md))。
- ログインは、すべてのアプリで Authentik の SSO(OIDC)にする(OpenWebUI・LiteLLM・Nextcloud Hub、AM を経由する APIM)。OIDC を持たず SAML だけを持つアプリ(TrueCommand)は、SAML にする。Ansible が管理するのは、OIDC の接続(Authentik の OIDC クライアントと、各アプリの接続先)まで。本体が OIDC を持たないアプリは、OPNsense と同じく Authentik の OIDC クライアントだけを置き、アプリ側の接続はアプリの画面で設定する。グループの作成、グループの所属、アプリケーションを使えるグループの結びつけ、Authentik の管理者権限は、Authentik の画面で設定する(状態)。例外は、認証プロキシで守る画面と TrueCommand を使えるグループだけ(後述)。権限はグループに付け、ユーザーには直接付けない。アプリは、Authentik が渡すグループ(`groups`)を見て権限を決める。
- Ansible が持つアカウントは、緊急用のユーザーだけにする。緊急用のパスワードは機械的に作った値をそのまま使う(人が決めるパスワードより強いため)。普段使うユーザーと、グループの所属は状態で、Authentik の画面で決める。MFA を登録していないユーザーには、ログインの途中で登録させる。
- Authentik には、Google でもログインできる(Authentik の外部のログイン元)。入れるのは、Authentik に作ってあるユーザーと、メールアドレスが一致する Google アカウントだけで、ユーザーを自動では作らない。Google でのログインでは Authentik の MFA を求めず、Google の2段階認証に任せる。パスワードでのログインも残す。OAuth クライアントの client_id と client_secret は `vault/authentik/google.yml` に置く。
- ログインの試行回数の制限は、Cloudflare で行う(WAF のレート制限。Cloudflare の画面で設定する)。ログインを持つ公開アプリは Tunnel に載せていて、LAN からのログインも Cloudflare を経由するため([network.md](network.md) の名前解決)。Authentik にも、IP ごとの制限を置く。ログインの失敗が成功を10回上回ると、その IP からのログインを拒否する(同じ IP からの成功は、失敗を1回ずつ打ち消す。最初の記録から1時間で解ける。緊急用の `akadmin` も同じ IP からは入れない)。Authentik の制限が効くのは、LAN 用の入口(`172.16.12.5`)へ直接届くログインだけで、Tunnel を通るログインには効かない(後述)。アプリ側のパスワードのログイン(緊急用)には、Authentik の制限は効かない。
- グループからアプリの権限への対応づけは、アプリの画面で行う。OpenWebUI は、管理画面の OAuth の設定で行う(`ENABLE_OAUTH_PERSISTENT_CONFIG` で、画面からの変更を許す。画面で保存した OAuth の設定は DB に残り、環境変数より優先される)。例外は LiteLLM と APIM で、LiteLLM はグループ `admins` を管理者にする対応づけだけを Ansible で設定し(`litellm_admin_groups`)、APIM は後述の対応づけを設定する。LiteLLM の管理画面を使えるユーザーは、Authentik でアプリケーションにグループを結びつけて、管理者だけに絞る。
- 緊急用のユーザー: 各アプリに、Authentik が使えないときのための、パスワードでログインする管理者を1つずつ残す(Authentik の `akadmin`、LiteLLM・Nextcloud Hub・APIM・AM・TrueCommand・Home Assistant の `admin`、OpenWebUI の `admin@<lab_domain>`・表示名 `Admin`)。名前は、各アプリの公式の既定に合わせる(Nextcloud Hub は、イメージに既定がなく、チャートの既定の `admin`。TrueCommand は、既定がなく、最初に画面を開いたときに作る。Home Assistant も既定がなく、最初の適用でオンボーディングの API から作る)。パスワードは機械的に作った 24〜32 文字の英数字で、vault にだけ置き、`ansible-vault view` で確認する。緊急用のログイン画面からパスワードの入力欄は隠さない。AM を経由する通常の SSO では AM のログインフォームを隠し、Authentik に直接進む。LiteLLM のマスターキーは API の鍵で、この規則の対象外。
- 認証プロキシ(Authentik の forward auth)は、自前のログインを持たない画面に掛ける(現在は Longhorn の管理 UI)。例外として、ユーザーを分けられず MFA も無い CLIProxyAPI の管理画面と AM の管理 UI・管理 API にも掛ける。また APIM のコンソール・管理 API はポータルの利用者と同じ SSO を使うため、画面の前で `admins` に限る。Authentik が使えないときはコンソールに届かないため、緊急用の `admin` は k3s01 の `k3s kubectl port-forward` と SSH のポート転送で管理 API を使う。ゲートウェイと発行済みの API キーは引き続き使える。OpenWebUI・LiteLLM には掛けない。自前の OIDC のログインがあり、掛けると、Authentik が使えないときに緊急用のユーザーへ届かなくなり、API キーでの利用(LiteLLM の `/v1` など)も止まるため。
  - 守る画面は、Authentik のアプリケーション(プロキシプロバイダー、アプリケーションごとの forward auth)として Blueprint で宣言する(`authentik_proxy_apps`)。問い合わせには、Authentik 内蔵のアウトポストが答える。アウトポストの設定(ブラウザを送る Authentik の URL など)も Blueprint で宣言する。
  - Traefik のミドルウェア(`authentik` namespace の `forward-auth`)を、守る画面の Ingress に掛ける。ミドルウェアが無いとき、Traefik はその画面を通さない。
  - 使えるのは、グループ `admins` のメンバーだけ。これだけは、Authentik の画面ではなく Blueprint で宣言する(`authentik_proxy_access_groups`)。守る画面の多くは自分で権限を分けられず、入れた全員がすべての操作をできる(APIM のコンソールは、利用者もログインできる)ため、結びつけを忘れても開かないようにする。グループ自体と所属は、Authentik の画面で作る。
- アプリの Pod が受ける通信は、NetworkPolicy で絞る。通すのは、同じ namespace、Traefik、名前を挙げた namespace だけ(各アプリの PostgreSQL は、オペレーターとそのアプリ。LiteLLM は OpenWebUI・`gravitee`・`touge`・`comu`。CLIProxyAPI と Kubernetes MCP Server は LiteLLM。LiveKit は comu、comu は LiveKit、Home Assistant は comu)。対象は `authentik`・`open-webui`・`litellm`・`kubernetes-mcp`・`cliproxy`・`nextcloud`・`gravitee`・`gravitee-am`・`truecommand`・`livekit`・`comu`・`home-assistant`・`touge`・`cloudflared` と各アプリの DB(`<アプリの namespace>-db`。`gravitee-db` は `cnpg-system` と `gravitee`、`gravitee-am-db` は `cnpg-system` と `gravitee-am`)の namespace と、Longhorn の管理 UI の Pod(Longhorn 本体の API は、Longhorn のチャートが置く NetworkPolicy が、Longhorn の Pod だけに絞っている)。外向きの通信は絞らない(LLM の API、Google、Let's Encrypt などへ出るため)。クラスタの基盤(`kube-system`、MetalLB、cert-manager、CloudNativePG のオペレーター、Longhorn の本体)には掛けない。
  - LoadBalancer で LAN に直接出すポート(LiveKit の映像・音声、Home Assistant のカメラの WebRTC)は、送信元を問わず通す(`helm_network_policy_open_ports`)。Traefik を通らず、LAN の端末から直接届くため。
  - 受信・送信の NetworkPolicy は namespace 作成後、Secret と Helm の前に適用する。初回起動と Helm での中断時にも通信を制限するため。
  - NetworkPolicy を置く namespace と、追加で通す namespace は、インベントリ(`inventory/group_vars/k3s.yml`)の表 `helm_network_policies` に1か所で宣言する。各アプリのロールは、自分の namespace が表に無ければ止まる(宣言を忘れて NetworkPolicy が消えないため)。
  - 送信元の IP による受け入れの制限(Traefik の許可リストなど)は、クラスタ内では設定しない。どこから届くかは、上流のルータ(OPNsense)で一律に管理する。
- 外部への公開は Cloudflare Tunnel で行う。公開するのは Authentik・OpenWebUI・Nextcloud Hub・TOUGE NOCTURNE と、APIM のポータル・ゲートウェイおよび AM のログイン中継。APIM のコンソール・管理 API と AM の管理 UI・管理 API は LAN と VPN からだけ使い、Authentik の認証プロキシで `admins` に限る。LiteLLM・CLIProxyAPI(プロバイダーの認証情報を持ち、API が課金や利用枠につながる)と Longhorn の管理 UI・TrueCommand・comu・LiveKit・Home Assistant は公開せず、LAN と VPN から使う(CLIProxyAPI は管理画面だけ。API はクラスタ内からだけ)。
  - 公開するホスト名は、インベントリ(`inventory/group_vars/k3s.yml`)の `cloudflared_hosts` に宣言する。ここに無いアプリは、LAN と VPN からだけ使う。
  - `cloudflared` を k3s で動かし、Traefik の Tunnel 専用の入口(クラスタ内だけで開く)につなぐ。公開するアプリだけを、この入口に載せる。LAN 用の入口(`172.16.12.5`)とは別にし、外から届く経路を入口で絞れるようにする。
  - Tunnel・経路表(ホスト名から向け先への対応)・DNS は、Cloudflare の画面で管理する(状態)。Ansible が持つのは、`cloudflared` のコネクタ(トークンは `vault/cloudflared/service.yml`)と、Traefik の Tunnel 専用の入口に載せるアプリ(`cloudflared_hosts`)。
  - 経路表の向け先は、すべてのホスト名で Traefik の Tunnel 専用の入口(`https://traefik-tunnel.kube-system.svc.cluster.local:443`)にする。外部に出るアプリは `cloudflared_hosts` で決まり、画面にホスト名を足しただけでは届かない。
  - `cloudflared` の Pod は、外向きの通信も NetworkPolicy で絞る(通すのは、クラスタ内の DNS、Tunnel 専用の入口、インターネットだけ)。経路表がコードの外にあるため、画面の誤りや Cloudflare のアカウントの乗っ取りで、LAN 用の入口・LAN の機器・クラスタ内の別のサービスを向け先にされても届かないようにする。「外向きの通信は絞らない」の例外。
  - 緊急用のユーザーのパスワードのログインは、外からは使えないようにする(Authentik が使えないときは、LAN か VPN から使う)。LAN と VPN からも公開ホスト名は Tunnel を通るため、Tunnel に載せたアプリの緊急用のログインは、使う端末の hosts ファイルで公開ホスト名を LAN 用の入口(`172.16.12.5`)に向けてから行う(オーナーの判断。OPNsense の設定も、LAN 専用のホスト名も増やさないため)。OpenWebUI・Nextcloud Hub・AM は、Tunnel 専用の入口でだけ、パスワードのログインのパスを通さない。APIM のポータル API は、どのパスでも `Authorization` の Basic でパスワードを受けるため、Tunnel 専用の入口では `Authorization` を持つ要求を通さない(ポータルの画面は Cookie だけを使う)。
  - Tunnel 専用の入口では、届いた転送ヘッダー(`X-Forwarded-*`)を信頼しない。Cloudflare は、クライアントが付けた `X-Forwarded-For` を消さずに後ろへ追記し、Authentik は先頭を使うため、信頼すると、外部から IP を偽って、ログインの失敗の制限をすり抜けることも、LAN の IP を名乗って LAN のログインを締め出すこともできる。入口に第三者のプラグインを入れて IP を直すことはしない。
  - そのため、Tunnel を通る通信は、アプリからはすべて `cloudflared` の Pod の IP に見える。Authentik のログインの失敗の制限は、Pod のネットワークからのログインには掛けない(掛けると、誰かの失敗で外部の全員が拒否される)。この例外は `cloudflared` だけでなく、すべての Pod に効く(クラスタ内の Pod は、公開ホスト名で Authentik へ届く)。Tunnel を通るログインの試行回数は、Cloudflare で絞る(前述)。Authentik の記録には、Tunnel を通るログイン(LAN からのものを含む)のクライアントの IP は残らない。
  - 入口を指定しない経路は、LAN 用の入口にだけ載る(Tunnel 専用の入口には、明示した経路だけを載せる)。認証プロキシで守る画面は、外部に公開しない(Tunnel 専用の入口の経路には、ミドルウェアが掛からない)。
- LAN内サービスへのリバースプロキシ(`k3s_lan_proxy`、namespace は `lan-proxy`): Proxmox の管理 UI を `<ノード名>.<lab_domain>` で公開する。対象は、インベントリの `pve` グループから導出する。
  - 宛先の証明書は検証しない(Proxmox の証明書が自己署名のため)。
  - 認証プロキシは掛けない(自前のログインを持つため)。Cloudflare Tunnel には載せない。
  - PBS は、接続したときに足す([network.md](network.md) の移行)。
  - Proxmox 以外の宛先は、インベントリの `lan_proxy_extra_services` に宣言する。現在は Hermes Agent の管理画面(開発専用機の `hermes.<lab_domain>`。[hermes.md](hermes.md))、ルータ(OPNsense)の管理画面(`opnsense.<lab_domain>` → `172.16.5.254:443`。宛先の証明書は検証しない)と、TrueNAS の管理画面(`truenas.<lab_domain>` → `truenas01` の 443。宛先の証明書は検証しない。ログインは TrueNAS 自身のもの)。
  - OPNsense の管理画面のログインは、OPNsense 側の OIDC で、Authentik に OIDC クライアント `opnsense` を置く(シークレットは `vault/opnsense/oidc.yml`)。OPNsense の OIDC の設定の Application code は `authentik` にする(コールバックのパス `/api/openidconnect/auth/callback/<Application code>` を、Authentik で完全一致で許可するため)。OPNsense 側の設定は、OPNsense の画面で行う(状態)。
  - Hermes の OPNsense 状態確認は、LiteLLM の MCP を経由する。OPNsense の `API` が発行する API キーを使い、LiteLLM には状態確認用の操作を登録する。MCP サーバーは HermesAgent の仮想キーに許可する([LiteLLM ロールの README](../../roles/k3s_litellm/README.md#opnsense-の状態を-mcp-で確認する))。
  - Proxmox の管理画面のログインは、Proxmox の OpenID のレルムで、Authentik に OIDC クライアント `proxmox` を置く(シークレットは `vault/proxmox/oidc.yml`)。Proxmox は開いている画面の URL をリダイレクト URI にするため、Authentik は `pve` グループの各ノードの公開ホスト名(`https://<ノード名>.<lab_domain>`)だけを許可する。IP で開いた画面からは SSO を使えない。レルムの設定は、Proxmox の画面で行う(状態)。
  - Hermes の Proxmox の状態確認は、LiteLLM の MCP を経由する。`API@authentik` が発行する API トークンを使う。トークンは権限を分離せず、`API@authentik` と同じ権限(`/` の `Administrator`)を持つ(オーナーの判断。Hermes に緊急対応も任せるため)。LiteLLM には状態確認用の操作だけを登録する(緊急対応の操作は登録していない)。MCP サーバーは HermesAgent の仮想キーに許可する([LiteLLM ロールの README](../../roles/k3s_litellm/README.md#proxmox-ve-の状態を-mcp-で確認する))。
- 公開ホスト名の DNS は、`*.<lab_domain>` を Ingress の VIP(`172.16.12.5`)へ向ける(Cloudflare の画面で管理する)。
- クラスタ内から公開ホスト名を引くと、Traefik の Service を返す(CoreDNS の `coredns-custom`)。Pod から Authentik への OIDC の通信が、外の DNS([network.md](network.md) の名前解決)に頼らないようにする。
- OpenWebUI はボリュームを持たず、データを PostgreSQL に置く。LLM への接続は OpenWebUI の管理画面で登録する。SSO でのアカウント作成(`ENABLE_OAUTH_SIGNUP`)とメールでの統合(`OAUTH_MERGE_ACCOUNTS_BY_EMAIL`)を有効にする。Authentik では、ユーザーが自分でメールアドレスを変えられないようにする。
- LiteLLM は `litellm_settings.drop_params: true` とし、接続先が対応しないパラメーターを除外する。ストリーミングの要求では、最初の応答が届くまで15秒ごとに SSE のコメントを送る(`sse_keepalive_ping_interval_seconds`。Cloudflare などの中継の時間切れを防ぐため。送ったあとの失敗は、HTTP のステータスではなくストリームの中のエラーとして届く)。設定は inventory の Helm values に宣言する。
- LiteLLM は、チャートの PostgreSQL を使わず、専用の PostgreSQL(`k3s_postgresql`)に接続する。`store_model_in_db` を有効にし、モデルは管理画面で登録する(状態。DB に残る)。プロバイダー間の負荷分散・会話単位のセッション固定・リトライ・フェイルオーバーは CLIProxyAPI が担い、LiteLLM はモデルごとに CLIProxyAPI の統一モデル名を1対1でつなぐパイプ(認証・仮想キー・利用履歴)に徹する(Auto Router・ルーティンググループ・フォールバックは使わず、二重のリトライとクールダウンを避けるため `num_retries: 0`・`disable_cooldowns: true` にする)。`litellm` グループは `k3s` を子に持つ。
- LiteLLM の仮想キーは認証の方法として Ansible で管理する。キーの論理名と利用範囲(許可モデル・予算・レート制限など)は `inventory/group_vars/litellm.yml`、秘密・ハッシュ・非公開の設定は `vault/litellm/keys.yml` に分ける。仮想キーは既存のハッシュで識別し、専用 playbook で宣言した設定だけを管理 API で更新する。Helm の適用とは分ける。通常適用ではキーの発行・停止・再発行を行わない。確認値を要求する専用のキー操作は、新しい秘密を暗号化保存してから管理 API で発行・利用停止・再開・ローテーションする。ローテーションは無料版のキー発行 API を使い、新キーの配布後に別操作で旧キーを停止する。中断時は同じ秘密で回復し、台帳は排他制御する。発行後は宣言した利用範囲と表示名も照合し、不一致なら処理中のまま保つ。利用サービスへの配布は手動。削除は行わない。プロバイダーの認証情報は `LITELLM_SALT_KEY`(`vault/litellm/service.yml`)で暗号化されて DB に残る。例外として、LiteLLM の MCP サーバー `litellm`(Hermes が LiteLLM を管理する。[hermes.md](hermes.md))が使う管理者のキーは、台帳の外で、管理者(`proxy_admin`)の専用ユーザー `litellm-mcp` に結びつけて作る(台帳はユーザーとロールに結びついたキーを扱わないため。オーナーの判断)。控えは `vault/litellm/api.yml`。
- Kubernetes MCP Server(`containers/kubernetes-mcp-server`)を、公式の OCI チャート(`oci://ghcr.io/containers/charts/kubernetes-mcp-server`)で `kubernetes-mcp` namespace に置く(オーナーの判断)。
  - Ingress は作らず、クラスタ内の ClusterIP Service(`http://kubernetes-mcp.kubernetes-mcp.svc.cluster.local:8080/mcp`)だけで待ち受ける。受信は NetworkPolicy で `kubernetes-mcp` と `litellm` namespace のみに絞る。
  - ServiceAccount には `cluster-admin` を結びつけ、LiteLLM の MCP サーバー `k3s` 経由で Hermes Agent から Pod の追加・削除を含むクラスタ操作を行えるようにする(オーナーの判断。[hermes.md](hermes.md))。状態(PVC や DB)は持たない。
- 汎用 API ゲートウェイとして Gravitee API Management(APIM) Community Edition と Gravitee Access Management(AM) Community Edition を置く。利用者は開発者ポータルで購読と API キーの発行を行い、ゲートウェイから LiteLLM やほかの API を使う(LiteLLM へログインする必要をなくすため)。
  - ブラウザのログインは Authentik → AM → APIM の SSO にする。APIM Community Edition は汎用の外部 OIDC プロバイダーである Authentik に直接接続できない(汎用 OpenID Connect は有料の Enterprise Edition の機能)。無料で使える LDAP はユーザーの初回作成時にしかロールを設定しないため、ログインのたびにロールの対応づけを再適用できる Gravitee AM を使う。AM は `full_profile` の userinfo で Authentik の `groups` を APIM に渡す。コンソールでは、ユーザーにロールを手で付けない。手で付けたロールは再同期で消えず、その範囲ではグループからの対応づけより優先されるため(グループから外しても権限が残る)。
  - 利用者が使う API の鍵は、すべて Gravitee のポータルで発行する(オーナーの判断)。クラスタ内のサービス同士は Gravitee を通さず、クラスタ内の DNS(`<Service>.<namespace>.svc.cluster.local`)で直接つなぐ。OpenWebUI は、利用者へ連絡してから止める。
  - Authentik のアプリケーションには `admins` と `externals` を画面で結びつける(状態)。APIM は `admins` に `ORGANIZATION:ADMIN` と `ENVIRONMENT:ADMIN`、それ以外のログイン可能なユーザーに `ORGANIZATION:USER` と `ENVIRONMENT:USER` を対応づける。API の登録は `admins` だけ、`externals` は購読・キー発行・呼び出しだけにし、発行者用のグループは設けない。
  - `gravitee.<lab_domain>` に APIM のポータル UI(`/`)・ポータル API(`/portal`)・ゲートウェイ(`/gateway`)と AM のログイン中継(`/auth`)を置き、Tunnel に載せる。APIM のコンソール(`/console`)・管理 API(`/management`)は `gravitee-console.<lab_domain>`、AM の管理 UI・管理 API は `gravitee-am.<lab_domain>` に置き、LAN と VPN だけにする。Tunnel に載せたホスト名には LAN からも Cloudflare を経由して届く(スプリット DNS を使わない。[network.md](network.md))ため、LAN と VPN だけで使う画面は、Tunnel に載せないホスト名に分ける。AM の管理 UI はベースパスを指定できず、ワイルドカード証明書は1階層だけを覆うため、別のホスト名は `<名前>.<lab_domain>` の形にする。
  - AM の管理 UI・管理 API と APIM のコンソール・管理 API は Authentik の forward auth で `admins` に限る。AM の管理ログインは組織ごとの単一のローカルアカウントで SSO を持たず、APIM はポータルの利用者と同じ SSO を使うため。
  - AM のセキュリティドメイン `apim` と Authentik への接続、APIM 用の OIDC クライアント `gravitee` は AM の画面で設定する(状態)。Ansible は AM と Authentik 側の OIDC クライアント `gravitee-am`・認証プロキシを置く。入力値は [AM ロールの README](../../roles/k3s_gravitee_am/README.md) に書く。AM のログイン中継の URL は `https://gravitee.<lab_domain>/auth` で、APIM からの通信も届くよう `gravitee.<lab_domain>` を `k3s_ingress_hosts` に加える。
  - ポータルはログイン必須(`forceLogin`)にし、匿名の API 一覧と自己登録を許さない。利用者の範囲を Authentik で管理するため。
  - グループから外したユーザーの発行済みキーは、管理者がコンソールで購読を閉じるまで使える。購読の終了は手動で行う(状態。[APIM ロールの README](../../roles/k3s_gravitee/README.md))。
  - Redis と Elasticsearch/OpenSearch は置かず、レート制限を DB で数える。Gravitee の分析機能は使わず、LLM の利用履歴は LiteLLM で見る。部品を最小限にするため。
  - LiteLLM の仮想キーを作り、コンソールで LiteLLM API と利用者の識別情報を渡すヘッダーポリシーを登録する(状態。[APIM ロールの README](../../roles/k3s_gravitee/README.md))。利用者ごとの利用を LiteLLM で確認するため。
  - APIM と AM はそれぞれ専用の PostgreSQL を `gravitee-db`・`gravitee-am-db` に置く。各コンポーネントは単一レプリカで HPA を無効にし、メモリの requests・limits を指定して `heavy_workloads` のノードに寄せる。少人数の利用で部品と負荷を抑えるため。
  - 緊急用に APIM の in-memory `admin` と AM の組織の `admin` を残し、既定の認証情報や秘密を使えないようにする。パスワードは vault に置く。APIM の `admin` は、Authentik が使えるときは認証プロキシを通ってコンソールで使い、Authentik が使えないときは k3s01 と SSH のポート転送で管理 API を使う([APIM ロールの README](../../roles/k3s_gravitee/README.md))。
  - ゲートウェイの外向き通信は絞らない。API を公開できるのは管理者だけで、外向き通信を絞らない共通の規則に従うため。
- CLIProxyAPI(CLI の OAuth の認証情報を、OpenAI 互換などの API として出すプロキシ)は、`cliproxy.<lab_domain>` で LAN に公開する。
  - 外から使えるのは管理画面だけ。API は、クラスタ内の Service からだけ使う(LiteLLM だけが使う。LAN のクライアントは LiteLLM を経由する)。
  - 管理画面は OIDC を持たず、ログインは共有の管理キー(`vault/cliproxy/service.yml`)だけ。LAN 用の経路は管理画面・管理 API・認証のコールバックに絞り、全経路に認証プロキシを掛ける。認証プロキシを通ったあとも、管理キーを求められる。
  - Authentik が使えないときは、k3s01 の上の `k3s kubectl port-forward` と SSH のポート転送で管理画面を使う(緊急用のユーザーの代わり)。
  - 設定・プロバイダーの認証情報・プラグイン・Antigravity CLI(`agy`)は、Longhorn のボリューム(2Gi、Pod は1つ、`helm.sh/resource-policy: keep` で保護)にファイルで置く。コンテナ内は公式のパス(設定 `/CLIProxyAPI/config.yaml`、認証情報 `/root/.cli-proxy-api`、プラグイン `/CLIProxyAPI/plugins`、プラグインのユーザー設定と署名鍵 `/root/.config`、`agy` バイナリ `/root/.local/bin`、`agy` の設定と認証 `/root/.gemini`、`cliproxy-antigravity` の複数アカウントのホーム `/root/.agy-accounts`)を使う。設定は PVC 内の `config/config.yaml` を `subPath` でマウントする。設定の初期値(API キーなど)は、設定ファイルが無いときだけ Ansible が渡し、以降は管理画面で変えた内容がファイルに残る(状態)。
  - Antigravity CLI(`agy`)は、公式の `cli-proxy-api` イメージに `curl` が含まれないため、Debian ベース(`glibc`・`curl` 付き)の公式イメージを使う `initContainer` で導入する(オーナーの判断)。PVC 内にバイナリが無いときだけ公式のインストールスクリプトを `curl` で実行し、一時展開先とプラグイン用の空の作業ディレクトリ(`/work/agy-workdir`)は作業用ディレクトリ(`/work`)に置く。インストールスクリプトは最新版を取得するため、バージョンを固定する規則の例外とする。複数アカウント分の `agy` 常駐プロセス(`mode: acp`)と一時的な高負荷に耐えられるよう、liveness・readiness プローブのタイムアウトと失敗許容回数、および CPU・メモリの上限に余裕を持たせ、`heavy_workloads` のノードに寄せる([hardware.md](hardware.md))。
  - LiteLLM は、クラスタ内の Service へ直接つなぐ。プロバイダー・アカウント間の負荷分散とフェイルオーバーは CLIProxyAPI が担い、会話の初回ターンを `round-robin` で分散し、2ターン目以降は `session-affinity`(LCP キャッシュ)で同じプロバイダー・アカウントへ固定して上流のプロンプトキャッシュを効かせる。複数プロバイダーにまたがるモデルは `oauth-model-alias` で統一モデル名に束ね、予備枠は認証ファイルの `priority` を下げて後ろへ回す(設定は管理画面・API で管理する状態)。
  - プラグインは有効にする(設定の初期値)。入れるのは、管理画面から公式ストアのもの(第三者の作者のものを含む)だけで、公式以外のストア(`plugins.store-sources`)は足さない。プラグインは CLIProxyAPI のプロセスの中で動き、認証情報に触れられるため、入れるものは人が選ぶ。
  - 入れたプラグインも、同じボリュームに置く。コンテナの中に置くと、Pod を作り直すたびに消えるため。
  - 管理画面のファイルは、CLIProxyAPI が GitHub の最新のリリースから取得する(バージョンを固定する規則の例外)。CLIProxyAPI に、取得するバージョンを指定する方法がないため。
- Nextcloud Hub を、ポータル(マニュアル・チャット・ファイル・予定の共有)として置き、LAN と Cloudflare Tunnel に公開する。公開ホスト名は `nextcloud.<lab_domain>`。
  - 使う機能は、Talk(チャットだけ)・ファイル・Collectives(マニュアル)・カレンダーと連絡先・Deck・External sites。
  - Talk は、通話を誰も始められないようにする。Talk を入れたあと、Talk の管理画面で通話の権限を設定する(状態)。通話用のサーバー(TURN・High-performance backend)は置かない。そのため、チャットの「入力中」の表示は出ない。
  - アプリは、既定で入っているものも含め、アプリストアを使える画面で追加・更新・有効化・無効化する(CLIProxyAPI のプラグインと同じく状態)。アプリとその版はボリュームの `custom_apps` と DB に保持し、バックアップで守る。Ansible が再現するのは、素の Nextcloud(インストール直後)と、ほかの決定のために要る設定だけ。
  - チャートは、コミュニティの `nextcloud/helm` で、公式の Docker イメージ(Apache 版)を使う。チャートに同梱の Bitnami のチャート(PostgreSQL・MariaDB・Redis)は使わない(Bitnami の無料のイメージは更新されないため)。DB は、ほかのアプリと同じく専用の PostgreSQL(`k3s_postgresql`)にする。
  - チャートの更新を待たずに本体の修正版を適用できるように、公式イメージのタグ(`nextcloud_version`)をチャートの版(`nextcloud_chart_version`)と別に固定する。本体と cron サイドカーは同じイメージを使う。
  - キャッシュは APCu だけにし、ファイルのロックは DB で行う(Redis は置かない)。使う人が少なく、部品を増やさないため。遅さが出たら、公式のイメージの Redis を足す。
  - バックグラウンドの処理(cron)は、チャートのサイドカー(同じ Pod の中のコンテナ)で動かす。別の CronJob にすると、別のノードで動いたときに Longhorn のボリューム(RWO)を付けられないため。
  - データは Longhorn のボリューム1つ(Pod は1つ)に置く。初期の容量は 50Gi で、使用量が7割を超えたら広げる(Longhorn のボリュームは付けたまま広げられるが、縮められない)。ユーザーごとの容量の上限は、既定で 10GB にする(`default_quota`)。Ansible は最初のインストールでだけこの初期値を設定し、その後の Nextcloud の画面での変更は保つ(状態)。
  - メモリを多く使うため、`heavy_workloads` のノードに寄せる([hardware.md](hardware.md))。
  - 設定は、Nextcloud の初期の値(インストール直後の値)のままにする。変えるのは、ほかの決定のために要るものだけ(以下)。
  - ログインは、`user_oidc` で Authentik の SSO にする。Nextcloud 本体は OIDC を持たないため、OPNsense と同じく、Ansible は Authentik の OIDC クライアント `nextcloud`(シークレットは `vault/nextcloud/oidc.yml`)だけを置く。`user_oidc` の導入と接続先の設定は、Nextcloud の画面で行う(状態。入力する値は [ロールの README](../../roles/k3s_nextcloud/README.md) に書く)。グループは、Authentik が渡すグループ(`groups`)を写し、グループのプロビジョニングを有効にする。管理者は Nextcloud の画面で付け、`admin` グループは写す対象に含めない(ホワイトリストの正規表現 `/^(?!admin$).*$/`。ログインのたびに外されないため)。画面で設定したプロバイダーが、公開ホスト名でクラスタ内の Authentik(プライベートの IP に解決する)へ届くよう、ローカルのアドレスへの通信を許す(`allow_local_remote_servers`。Nextcloud の既定では拒む)。そのため、ユーザーが指定する URL(カレンダーの購読、リンクのプレビューなど)でも、Nextcloud から LAN とクラスタ内へ届く。届く先は、ルータと NetworkPolicy で絞る。
  - 緊急用の `admin` は、最初のインストールのときに、チャートが vault のパスワードで作る。`admin` にはアプリパスワードを作らない(外からも使えるため)。
  - LiteLLM の MCP が使う専用のユーザー `API` は、ほかの人と同じく Authentik の SSO で作り、アプリパスワードだけで使う(状態。[hermes.md](hermes.md))。
  - クライアント(同期・カレンダー・連絡先)には、アプリパスワードだけを使わせる(`token_auth_enforced`)。外からのクライアントは、ブラウザで Authentik にログインして、端末ごとのアプリパスワードを受け取る(Login Flow v2)。Tunnel 専用の入口で塞ぐのは、パスワードを受け取るパスだけで、このログインの流れは通す。
  - ログインの失敗の制限(IP ごと)は、Authentik と同じく、Pod のネットワークからの通信には掛けない(Tunnel を通る通信は、すべて `cloudflared` の Pod の IP に見えるため)。LAN 用の入口へ直接届く通信だけ、クライアントの実 IP で数える。試行回数は Cloudflare のレート制限で絞り(LAN からの通信も Tunnel を通るため)、対象に Nextcloud のログインと、同期・カレンダーのパス(`/remote.php` など)を含める。
  - 分割アップロードの大きさは 20MiB にする(`files.chunked_upload.max_size`)。Cloudflare の1リクエストの上限(100MB)を超えないため。分割に対応しないクライアントで 100MB を超えるファイルは、LAN か VPN から、送る端末の hosts ファイルで公開ホスト名を LAN 用の入口(`172.16.12.5`)に向けてから送る(LAN と VPN からも公開ホスト名は Tunnel を通るため。オーナーの判断)。iOS のアプリのバックグラウンドのアップロードが分割に従うかは、実機で確かめる。
  - External sites に並べるサイトと、その表示(リンクにするか、埋め込むか)は、画面で設定する(状態)。使い方に合わせて変わるため。
  - 各サービスの状態を一覧で表示するダッシュボードは置かない。ポータルは Nextcloud Hub にする。
- TrueCommand(TrueNAS をまとめて管理する画面)を、`truecommand.<lab_domain>` で LAN に公開する。
  - チャートは TrueCharts の `truecommand` で、公式のイメージを使う(オーナーの判断)。チャートが動作を確かめている Kubernetes の範囲は、このクラスタの k3s より古い。
  - 状態(設定、登録した TrueNAS とその認証情報、ユーザー、収集した統計)は、Longhorn のボリューム1つ(Pod は1つ。初期の容量は 10Gi)に置き、バックアップで守る。登録する TrueNAS、TrueCommand の中の権限は、TrueCommand の画面か API で設定する(状態)。
  - TrueNAS(`truenas01`)は、TrueNAS の管理者 `truenas_admin` のパスワードで登録する(オーナーの判断)。パスワードは機械的に作った値で、`vault/truenas/service.yml` に置き、TrueNAS の画面で同じ値に変える。
  - ログインは SAML で Authentik にする(TrueCommand は OIDC を持たない。オーナーの判断)。Ansible は、Authentik の SAML のアプリケーション `truecommand`(`authentik_saml_apps`)だけを置き、TrueCommand の側の SAML の設定は TrueCommand の画面で行う(状態。入力する値は [ロールの README](../../roles/k3s_truecommand/README.md) に書く)。
  - 使えるのは、グループ `admins` のメンバーだけ。TrueCommand の SAML はグループに対応せず、入れた人をアプリの側で絞れないため、認証プロキシと同じく、結びつけを Blueprint で宣言する(`access_groups`)。
  - Authentik に渡す属性は、TrueCommand の公式の文書に合わせる(`unique_name`・`display_name`・`email`。NameID は persistent)。
  - 緊急用の `admin` は、最初に画面を開いたときに作る(最初に開いた人が管理者を作れるため、適用したらすぐに作る)。パスワードは `vault/truecommand/service.yml`。
  - 認証プロキシは掛けない(自前のログインを持ち、掛けると Authentik が使えないときに緊急用の `admin` へ届かないため)。
- 自作の comu(家の中の端末を、音声とカメラでつなぐアプリ)を、`comu.<lab_domain>` で LAN に公開する。
  - チャートは、comu のリポジトリが出す `oci://ghcr.io/chacchan/charts/comu`(イメージも同じ版)。チャートの Ingress と NetworkPolicy は使わず、ほかのアプリと同じく `k3s` ロールとインベントリの表で置く。
  - データは、専用の PostgreSQL(`comu-db`)に置く。Redis はチャートが置き、ボリュームを持たない(消えてよいものだけを置く)。
  - ログインは、Authentik の OIDC クライアント `comu`(シークレットは `vault/comu/oidc.yml`。リダイレクト URI は `https://comu.<lab_domain>/api/auth/callback`)で行う。comu は ID トークンの `groups` で権限を決め、`admins` を管理者にする(オーナーの判断)。アプリケーションを使えるグループの結びつけは、Authentik の画面で行う(状態)。
  - 天気・ニュース・カメラは、Home Assistant にあるものを使う。comu の api は、クラスタ内の Service で Home Assistant の API につなぐ。トークンは、OIDC のユーザーが発行した長期のアクセストークン(`vault/home_assistant/service.yml`。オーナーの判断)。
  - 部屋の絵の候補を作る LLM は、クラスタ内の Service(`http://litellm.litellm.svc.cluster.local:4000`)で LiteLLM へ直接つなぐ。専用の LiteLLM 仮想キー(`comu`、`deepseek-v4.1-flash-eco` のみ許可)を発行して `vault/comu/service.yml` に置き、モデルは `deepseek-v4.1-flash-eco`・推論の強さは `max` を使う(オーナーの判断)。
  - 映像・音声は、別に入れた LiveKit を使う。Cloudflare Tunnel は映像・音声(UDP)を通せないため、LAN と VPN からだけ使う。
  - comu はパスワードのログインを持たないため、緊急用のユーザーを置かない。Authentik が使えない間は、新しくログインできない。
- LiveKit(映像・音声の SFU)を、公式のチャート(`livekit-server`)で、comu と別の namespace(`livekit`)に置く(オーナーの判断)。
  - 合図(WebSocket)は Ingress の `livekit.<lab_domain>`。映像・音声は、MetalLB の専用の IP(`172.16.12.7`)の LoadBalancer で LAN に出す(UDP 7882 に束ね、TCP 7881 を控えにする。オーナーの判断)。Pod がどのノードに移っても、端末から見える IP は変わらない。チャートの既定のノードのネットワーク(`hostNetwork`)は使わない。
  - LoadBalancer は `externalTrafficPolicy: Local` にし、端末の IP を保つ。MetalLB は、LiveKit の Pod がいるノードからこの IP を広告する。
  - LAN と VPN の端末から `172.16.12.7` の UDP 7882・TCP 7881 へ届くよう、OPNsense で通す(ルータの設定。状態)。
  - LiveKit 本体のイメージは、チャートの既定の版より新しい版を使う(`livekit_version`。オーナーの判断)。チャートの更新が本体より遅いため。
  - API の鍵は `vault/livekit/service.yml` に置き、comu にも同じ組を渡す。参加・退出は、webhook で comu に知らせる。
  - 状態を持たない(ボリュームは無い)。
- Home Assistant を、コミュニティのチャート(`pajikos/home-assistant-helm-chart`。オーナーの判断)で、`ha.<lab_domain>` に置き、LAN と VPN からだけ使う(家の機器を操作する画面のため。オーナーの判断)。
  - 状態(設定・統合・Marketplace で入れた拡張・履歴の DB)は、Longhorn のボリューム1つ(Pod は1つ。初期の容量は 5Gi)の `/config` に置き、バックアップで守る。チャートは、設定ファイルと、X-Forwarded-For を信じる送信元(Pod のネットワーク `10.42.0.0/16` だけ。LAN の端末には名乗らせない)を、最初のインストールでだけ置く。以降は Home Assistant の画面で変える(状態)。
  - Pod はノードのネットワーク(`hostNetwork`)を使わない。mDNS などの自動の発見は、VLAN12 の外の機器に届かないため。
  - カメラの映像は、同じ Pod のサイドカー(常に動く initContainer)の go2rtc(公式のイメージ `alexxit/go2rtc`)が中継する(オーナーの判断)。Home Assistant に内蔵の go2rtc は、WebRTC の接続先に Pod の IP しか伝えられず、LAN の端末から届かないため。WebRTC の口(TCP・UDP の 8555)は、LiveKit と同じく MetalLB の専用の IP(`172.16.12.8`)の LoadBalancer(`externalTrafficPolicy: Local`)で LAN に出し、go2rtc は端末に、この IP を接続先として伝える。go2rtc の API は Pod の中(`127.0.0.1`)だけで待ち受け、Home Assistant が使う。go2rtc の版は、Home Assistant が想定する版(go2rtc の統合の `RECOMMENDED_VERSION`)に合わせる。
  - Home Assistant にサイドカーの go2rtc を使わせる設定(`configuration.yaml` の `go2rtc:` の `url:`)は、チャートが最初のインストールで置く設定ファイルに含める(オーナーの判断)。以降の設定ファイルは状態のまま。
  - LAN と VPN の端末から `172.16.12.8` の TCP・UDP 8555 へ届くよう、OPNsense で通す(ルータの設定。状態)。
  - ログインは、hass-oidc-auth による Authentik の OIDC(クライアント `home-assistant`。シークレットは `vault/home_assistant/oidc.yml`。リダイレクト URI は `https://ha.<lab_domain>/auth/oidc/callback`)にする。Home Assistant の本体は OIDC を持たないため、OPNsense と同じく、Ansible は Authentik の OIDC クライアントだけを置き、hass-oidc-auth の導入(Home Assistant の Marketplace)と接続の設定は Home Assistant の画面で行う(状態。オーナーの判断。入力する値は [ロールの README](../../roles/k3s_home_assistant/README.md) に書く)。
  - 使えるのは、グループ `admins` のメンバーだけ(オーナーの判断)。Authentik の画面でアプリケーション `home-assistant` に `admins` を結びつけ(状態)、hass-oidc-auth でも、管理者とユーザーのグループを `admins` にして、ほかの人を拒む。認証プロキシは掛けない(スマホのアプリが使えなくなり、Authentik が使えないときに緊急用の `admin` へ届かないため)。
  - API は、OIDC のユーザー(`admins`)が Home Assistant の画面で発行する長期のアクセストークンで使う(状態。オーナーの判断)。Ansible は発行できない(ユーザーのログインが要る)ため、値は `vault/home_assistant/service.yml` に手で控える。トークンは発行したユーザーの権限を持ち、Authentik のグループから外しても失効しないため、外した人のトークンは Home Assistant の画面で消す。
  - 緊急用の `admin` は、Home Assistant が最初に開いた人に管理者を作らせるため、Ansible が適用の直後にオンボーディングの API で作る(パスワードは `vault/home_assistant/service.yml`)。オンボーディングの残りは、`admin` で画面から行う。
- 自作の Web ゲーム TOUGE NOCTURNE(朧峠)を、`touge.<lab_domain>` で LAN と Cloudflare Tunnel に公開する(オーナーの判断)。
  - チャートは、リポジトリが出す `oci://ghcr.io/chacchan/charts/touge-nocturne`(イメージも同じ版)。チャートの Ingress は使わず、ほかのアプリと同じく `k3s` ロールとインベントリの表(`cloudflared_hosts`・`helm_network_policies`)で置く。
  - DB はチャート同梱の PostgreSQL を使わず、ほかのアプリと同じく専用の PostgreSQL(`k3s_postgresql`、`touge-db` namespace)に置く。音声モデル(`tts`、1Gi)と AI デスクのレポート(`desk`、1Gi)は Longhorn のボリュームに置く(Pod は1つ、戦略は `Recreate`)。`APP_KEY`・`REVERB_APP_KEY`・`REVERB_APP_SECRET` は Secret で固定するため、チャートの `keys` PVC は無効にする。バックアップは Longhorn の日次 NFS バックアップで守るため、チャートの `backup` CronJob は無効にする。
  - ログイン(任意のアバター・記録連携)は、Authentik の OIDC クライアント `touge`(シークレットは `vault/touge/oidc.yml`。リダイレクト URI は `https://touge.<lab_domain>/api/auth/callback`)で行う。ゲストとしてそのまま遊べるゲームのため、緊急用の管理者は置かない。
  - LLM は Gravitee を通さず、クラスタ内の Service(`http://litellm.litellm.svc.cluster.local:4000/v1`)で LiteLLM へ直接つなぐ(クラスタ内のサービス同士は直接つなぐ規則に従う)。専用の LiteLLM 仮想キー(`touge`、利用する2モデルのみ許可)を発行し、Secret の `LLM_KEY_HEADER=Authorization`・`LLM_API_KEY=Bearer <トークン>` で渡す。

### 未決(クラスタ内アプリ)

- `HermesAgent`(`hermes`)の仮想キーの許可モデルを絞るか。現在は `all-proxy-models` で、意図しないモデルや利用枠を多く消費するモデルにも届く。
- LiteLLM の仮想キーを利用サービスへ配布する自動化。既存キーの平文をハッシュから復元することはできない。Gravitee の利用者向けキーはポータルで発行する決定を保つ。
- OpenWebUI を止める時期と手順(利用者への連絡のあと)。
- 緊急用の `akadmin` を、外からのログインで拒否する方法。Authentik のログインは全員が同じ経路を通るため、経路では塞げない。`akadmin` の API トークン(`vault/authentik/service.yml`)も、外から Authentik の API に使える(MFA も試行回数の制限も通らない)。API のパスは画面も使うため、経路では塞げない。
- LAN からのログインと、Cloudflare のレート制限。LAN のクライアントは、Cloudflare からは NAT の外側の IP に見え、誰かの失敗で LAN の全員が拒否される。

## 未決

- PostgreSQL の時点を指定した復旧(CloudNativePG のバックアップ)を足すか。S3 互換のストレージが要り、NFS のバックアップ先では使えない。
- `ssd01` に収まらない容量が要るときの、ディスクの置き先(k3s01 のディスクを、pve01 の `ssd03` へ移すなど)。Nextcloud Hub のボリュームの容量と合わせて決める。
