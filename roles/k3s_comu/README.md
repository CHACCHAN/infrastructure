# k3s_comu

自作の comu(家の中の端末を、音声とカメラでつなぐアプリ)を、comu のチャート(`oci://ghcr.io/chacchan/charts/comu`)で k3s に置き、`https://<comu_host>` で LAN に公開する。専用の PostgreSQL も作る。設計は [docs/design/k3s.md](../../docs/design/k3s.md)(「クラスタ内アプリの構成」)。チャートの使い方は、comu のリポジトリの `docs/release.md`。

## 使い方

`playbooks/k3s/comu.yml` から使う([playbooks/k3s/README.md](../../playbooks/k3s/README.md))。変数の一覧は `ansible-doc -t role k3s_comu` と `defaults/main.yml`。版を上げるときは、`comu_chart_version` を新しいリリースの版にする(イメージも同じ版になる。DB の migration は、api の Pod が起きる前に流れる)。

前提:

- CloudNativePG のオペレーターと Longhorn が入っている(専用の PostgreSQL)。
- LiveKit が入っている(`playbooks/k3s/livekit.yml`)。comu は LiveKit と同じ API の鍵(`vault/livekit/service.yml`)を使う。
- Authentik の OIDC クライアント `comu`(`playbooks/k3s/authentik.yml`)。
- Home Assistant が入っていて(`playbooks/k3s/home_assistant.yml`)、長期のアクセストークン `vault_home_assistant_api_token`(`vault/home_assistant/service.yml`)がある。comu の api は、クラスタ内の Service で Home Assistant につなぎ、天気・ニュース・カメラを使う。
- LiteLLM の仮想キー(`comu`)を発行済みで、`vault/comu/service.yml` の `vault_comu_llm_api_key` に控え、`helm_network_policies.litellm` に `comu` を含めて `playbooks/k3s/litellm.yml` を適用している。

## 処理の流れ

[k3s_postgresql](../k3s_postgresql/README.md) で専用の PostgreSQL(`comu-db`)を作り、[k3s](../k3s/README.md) ロールに、秘密の Secret(`comu-secrets`。DB の接続先・OIDC のシークレット・LiveKit の鍵・Home Assistant のトークン・LiteLLM の API キー)、チャートの values、Ingress、NetworkPolicy(同じ namespace・Traefik・LiveKit)を渡して適用する。チャートの Ingress と NetworkPolicy は使わない。

## ログイン

- Authentik の OIDC でログインする。ID トークンの `groups` に `comu_admin_group`(`admins`)を持つ人が、comu の管理者になる。
- 使える人は、Authentik の画面で、アプリケーション `comu` にグループを結びつけて決める(状態)。
- パスワードのログインは無く、緊急用のユーザーは置かない。

## 注意

- Cloudflare Tunnel には載せない(`cloudflared_hosts` に入れると、このロールが止まる)。映像・音声(LiveKit)が Tunnel を通らないため。
- タブレットの APK は、つなぐ先を `https://<comu_host>` にして使う。
- Redis はボリュームを持たない。止まると、ログインしている人はログインし直しになる。
