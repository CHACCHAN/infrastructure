# k3s_livekit

LiveKit(映像・音声の SFU)を、公式のチャート(`livekit-server`)で k3s に置く。合図(WebSocket)は `https://<livekit_host>` で、映像・音声は MetalLB の専用の IP(`livekit_rtc_address`)で LAN に出す。自作の comu が使う。設計は [docs/design/k3s.md](../../docs/design/k3s.md)(「クラスタ内アプリの構成」)。

## 使い方

`playbooks/k3s/livekit.yml` から使う([playbooks/k3s/README.md](../../playbooks/k3s/README.md))。変数の一覧は `ansible-doc -t role k3s_livekit` と `defaults/main.yml`。

前提:

- MetalLB に、LiveKit のプール(インベントリの `metallb_extra_pools` の `livekit`)がある(`playbooks/k3s/metallb.yml`)。
- LAN と VPN の端末から、`livekit_rtc_address` の UDP 7882・TCP 7881 へ届く(OPNsense で通す)。

## 処理の流れ

[k3s](../k3s/README.md) ロールに、次を渡して適用する。

- API の鍵の Secret(`livekit-keys`)。LiveKit は、このファイルから鍵を読む(ConfigMap には置かない)。
- チャートの values。ノードのネットワーク(`hostNetwork`)を使わず、映像・音声の UDP を1つのポートに束ね、端末へ知らせる IP を `livekit_rtc_address` にする。参加・退出を `livekit_webhook_urls`(comu)へ知らせる。
- 映像・音声の LoadBalancer の Service(`livekit-server-rtc`。`externalTrafficPolicy: Local`)。
- 合図の Ingress と、NetworkPolicy(同じ namespace・Traefik・comu と、映像・音声のポートは送信元を問わず通す)。

## 注意

- 状態を持たない(ボリュームは無い)。Pod を作り直すと、進行中の通話は切れる。
- チャートは、ノードのネットワークを使わないときも、映像・音声のポートを `hostPort` で開く。Pod がいるノードの IP の同じポートでも届く。
- チャートの更新は本体より遅いため、本体のイメージの版(`livekit_version`)はチャートと別に上げる。上げるときは、LiveKit の CHANGELOG で設定の変更を確かめる。
- Cloudflare Tunnel には載せない(`cloudflared_hosts` に入れると、このロールが止まる)。
