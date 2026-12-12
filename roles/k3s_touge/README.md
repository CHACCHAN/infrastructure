# k3s_touge

自作の Web ゲーム TOUGE NOCTURNE(朧峠)を、リポジトリのチャート(`oci://ghcr.io/chacchan/charts/touge-nocturne`)で k3s に置き、`https://<touge_host>` で公開する。専用の PostgreSQL も作る。設計は [docs/design/k3s.md](../../docs/design/k3s.md)(「クラスタ内アプリの構成」)。

## 使い方

`playbooks/k3s/touge.yml` から使う([playbooks/k3s/README.md](../../playbooks/k3s/README.md))。変数の一覧は `ansible-doc -t role k3s_touge` と `defaults/main.yml`。版を上げるときは、`touge_chart_version` を新しいリリースの版にする(イメージも同じ版になり、起動時にマイグレーションが流れる)。

前提:

- CloudNativePG のオペレーターと Longhorn が入っている(専用の PostgreSQL と `tts`・`desk` の PVC)。
- Authentik の OIDC クライアント `touge`(`playbooks/k3s/authentik.yml`。リダイレクト URI は `https://<touge_host>/api/auth/callback`)。
- LiteLLM の仮想キー(`touge`)を発行済みで、`vault/touge/service.yml` の `vault_touge_llm_api_key` に控え、`helm_network_policies.litellm` に `touge` を含めて `playbooks/k3s/litellm.yml` を適用している。
- 外部公開(`cloudflared_hosts` に `touge_host` があるとき)では、Cloudflare の画面で Public Hostname `<touge_host>` の向け先を `https://traefik-tunnel.kube-system.svc.cluster.local:443` に登録する([k3s_cloudflared](../k3s_cloudflared/README.md))。

## 処理の流れ

[k3s_postgresql](../k3s_postgresql/README.md) で専用の PostgreSQL(`touge-db`)を作り、[k3s](../k3s/README.md) ロールに、秘密の Secret(`touge-nocturne-secrets`)、チャートの values、Ingress(LAN と Cloudflare Tunnel の入口)、NetworkPolicy(同じ namespace と Traefik)を渡して適用する。チャート同梱の PostgreSQL・バックアップ CronJob・keys 用 PVC・Ingress は無効にし、永続データ(`touge-db`・`tts`・`desk`)は Longhorn のボリュームと日次 NFS バックアップで守る。

## 注意

- 初回起動時のみ `tts-fetch` initContainer が音声モデル(約 400MB)を `tts` PVC へ取得するため、起動に数分掛かる。
- チャートの Deployment は `podAnnotations` を持たないため、デプロイ後に Secret の値だけを変えた場合は Pod を再起動して読み直す。
- 会員ログインは Authentik の OIDC(ゲストでも遊べ、ログインすると記録が引き継げる)。緊急用の管理者は置かない。
