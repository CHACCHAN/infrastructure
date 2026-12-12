# k3s_home_assistant

Home Assistant を、コミュニティのチャート([pajikos/home-assistant-helm-chart](https://github.com/pajikos/home-assistant-helm-chart))で k3s に置き、`https://<home_assistant_host>` で LAN に公開する。設計は [docs/design/k3s.md](../../docs/design/k3s.md)(「クラスタ内アプリの構成」)。

## 使い方

`playbooks/k3s/home_assistant.yml` から使う([playbooks/k3s/README.md](../../playbooks/k3s/README.md))。変数の一覧は `ansible-doc -t role k3s_home_assistant` と `defaults/main.yml`。版を上げるときは、`home_assistant_chart_version` を上げる(Home Assistant のイメージは、チャートの appVersion の版になる)。

前提:

- Longhorn が入っている(状態のボリューム)。
- MetalLB に、カメラの WebRTC のプール(`home_assistant_webrtc_pool`。インベントリの `metallb_extra_pools`)を足してある(`playbooks/k3s/metallb.yml`)。
- OPNsense で、LAN と VPN の端末から `home_assistant_webrtc_address` の TCP・UDP `home_assistant_webrtc_port` へ通してある。
- SSO でログインするには、Authentik の OIDC クライアント `home-assistant`(`playbooks/k3s/authentik.yml`)と、Home Assistant に入れた hass-oidc-auth(後述)が要る。

## 処理の流れ

[k3s](../k3s/README.md) ロールに、チャートの values、Ingress、カメラの WebRTC の LoadBalancer、NetworkPolicy(同じ namespace・Traefik・comu と、WebRTC のポート)を渡して適用する。チャートの Ingress は使わない。

- カメラの映像は、同じ Pod のサイドカーの go2rtc が中継する。Home Assistant は Pod の中の go2rtc の API を使い、ブラウザやアプリは、WebRTC で `home_assistant_webrtc_address`(TCP・UDP の `home_assistant_webrtc_port`)へ直接つなぐ。カメラは、今までどおり Home Assistant の画面で足す(Home Assistant が go2rtc に登録する)。

- 最初のインストールでだけ、チャートの初期化のコンテナが、設定ファイル(`configuration.yaml`。サイドカーの go2rtc を使う設定を含む)と、リバースプロキシの設定(`/config/.storage/http`。X-Forwarded-For を信じる送信元は `home_assistant_trusted_proxies`)を置く。以降は上書きしない(状態。Home Assistant の画面で変える)。
- 適用したあと、オンボーディングの管理者がまだ無ければ、緊急用の管理者 `admin` を作る(Home Assistant は、最初に開いた人に管理者を作らせるため)。パスワードは `vault_home_assistant_admin_password`(`ansible-vault view vault/home_assistant/service.yml`)。

## 最初に行うこと

1. `https://<home_assistant_host>` を開き、緊急用の `admin` でログインして、オンボーディングの残り(場所・単位・分析など)を終える。
2. 設定 → Marketplace を開き、コミュニティの拡張についての警告を受け入れる(受け入れるまで、拡張を入れられない)。
3. Marketplace で「OpenID Connect」(hass-oidc-auth)を探して入れ、Home Assistant を再起動する。一覧に無ければ「Add from link」で `christiaangoossens/hass-oidc-auth` を足す(GitHub のアカウントとの接続が要る)。更新は、設定 → 更新 に出る。
4. 設定 → デバイスとサービス → 統合を追加 → OpenID Connect/SSO Authentication で、authentik を選び、次を入れる。
   - Discovery URL: `https://<authentik_host>/application/o/home-assistant/.well-known/openid-configuration`
   - Client ID: `home-assistant`
   - Client Secret: `vault_home_assistant_oidc_client_secret`(`ansible-vault view vault/home_assistant/oidc.yml`)
   - Groups & Role Configuration: 管理者のグループ(admin)と、ユーザーのグループ(user)の両方を `admins` にする(ユーザーのグループを指定すると、どちらのグループにも無い人を拒む)。
   - User Linking: 有効にしない(同じユーザー名の既存のユーザーに、MFA なしで入れてしまうため)。

## ログイン

- 普段は、ログイン画面から Authentik の OIDC でログインする。使えるのは、Authentik のグループ `admins` のメンバーだけ。Authentik でアプリケーション `home-assistant` に `admins` を結びつけ(状態)、hass-oidc-auth でも `admins` だけを入れる。初めてログインした人は、Home Assistant の管理者になる。
- hass-oidc-auth が付ける役割は、ユーザーを作ったときにだけ決まる。グループから外した人は、Home Assistant の画面でユーザーを無効にする。
- API は、長期のアクセストークンで使う。OIDC でログインし、プロフィール → セキュリティ → 長期間有効なアクセストークン で発行して、`ansible-vault edit vault/home_assistant/service.yml` で `vault_home_assistant_api_token` に入れる(トークンは一度しか表示されない)。トークンは発行したユーザーの権限を持ち、Authentik のグループから外しても使えるため、外した人のトークンは同じ画面で消す。
- Authentik が使えないときは、同じログイン画面のほかのログイン方法から、緊急用の `admin` でログインする。公開は LAN と VPN だけなので、パスワードのログインは外からは届かない。

## 注意

- 設定・統合・Marketplace で入れた拡張・履歴の DB は、Longhorn のボリューム(`home_assistant_storage_size`、既定 5Gi)の `/config` に置く(状態。Longhorn のバックアップで守る)。使用量が7割を超えたら広げる(縮められない)。
- Pod が受ける通信は、同じ namespace・Traefik・comu に絞る(NetworkPolicy)。comu の api は、長期のアクセストークンで、クラスタ内の Service から API を使う。家の機器へは Pod から出ていく。
- Pod はノードのネットワーク(`hostNetwork`)を使わない。mDNS などで家の機器を自動で見つける機能は、VLAN12 の外の機器には届かない。機器は IP を指定して足す。
- Home Assistant を上げるときは、go2rtc の統合が想定する版(`RECOMMENDED_VERSION`)を確かめ、`home_assistant_go2rtc_version` を合わせる。
- Cloudflare Tunnel には載せない(`cloudflared_hosts` に入れると、このロールが止まる)。認証プロキシも掛けない(スマホのアプリが使えなくなり、Authentik が使えないときに緊急用の `admin` へ届かないため)。
