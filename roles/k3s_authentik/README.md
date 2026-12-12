# k3s_authentik

Authentik(IdP)を Helm で入れ、アプリの OIDC クライアント・SAML のアプリケーション・認証プロキシを Blueprint で宣言する。設計は [docs/design/k3s.md](../../docs/design/k3s.md)(「クラスタ内アプリの構成」「再現性の範囲」)。

## 使い方

`playbooks/k3s/authentik.yml` から使う([playbooks/k3s/README.md](../../playbooks/k3s/README.md))。変数の一覧は `ansible-doc -t role k3s_authentik` と `defaults/main.yml`。

前提: CloudNativePG のオペレーターが入っている(`playbooks/k3s/cnpg.yml`)。専用の PostgreSQL(namespace `authentik-db`)は、このロールが [k3s_postgresql](../k3s_postgresql/README.md) で作る。

## 処理の流れ

[k3s](../k3s/README.md) ロールに、チャートと、設定の Secret(`authentik-config`)、Blueprint の ConfigMap を渡して適用する。

- OIDC クライアントの `client_id` は slug と同じ。`client_secret` は、アプリ側の vault ファイル(`vault/openwebui/oidc.yml` など)の値を、Authentik の Blueprint と、アプリの Secret の両方に渡す。そのため、Authentik を先に完成させなくても、アプリを先に入れられる。
- クライアントを足すときは、`authentik_oidc_clients` に足し、`playbooks/k3s/authentik.yml` の `authentik_oidc_client_secrets` に secret を足す。`offline_access: true` を付けたクライアントは、`offline_access` スコープと `refresh_token` グラントを許可する(有効期限やローテーションは Authentik の既定のまま)。
- OIDC を持たず SAML だけを持つアプリ(`authentik_saml_apps`。現在は TrueCommand)には、SAML のプロバイダーとアプリケーションを置く。署名は Authentik の自己署名の証明書で、アプリにはメタデータの URL(`https://<authentik_host>/application/saml/<slug>/metadata/`)を渡す。アプリが読む属性は、`attributes` でユーザーの項目(`username`・`name`・`email`)から作る。使えるのは `access_groups` のどれかのメンバーだけ(アプリの側でグループを見られないため。グループが無い間は、誰も使えない)。
- Blueprint は3つ(`oidc-clients`、認証プロキシの `forward-auth`、SAML の `saml-apps`)。Authentik が ConfigMap の変更を検知して適用する。playbook は適用の成否を見ないので、Authentik の画面(Customization → Blueprints)で `successful` を確かめる。
- IP ごとに、ログインの失敗が成功を `authentik_login_failure_limit` 回だけ上回ると、その IP からのログインを拒否する(同じ IP からの成功は、失敗を1回ずつ打ち消す。最初の記録から `authentik_login_failure_expiry` 秒で解ける。緊急用の `akadmin` も同じ IP からは入れない)。解除を待てないときは、別の IP から入るか、ログイン済みのセッションで管理画面の Reputation の記録を消す。
- MFA を登録していないユーザーには、ログインの途中で登録させる(`authentik_mfa_required`)。
- 自前のログインを持たない画面や管理画面(`authentik_proxy_apps`。既定は Longhorn の管理 UI、CLIProxyAPI の管理画面、AM の管理 UI・管理 API、APIM のコンソール・管理 API)を、認証プロキシ(forward auth)で守る。Blueprint がプロキシプロバイダーとアプリケーションを作り、Authentik 内蔵のアウトポストに受け持たせる。Traefik のミドルウェア(`authentik_forward_auth_middleware`)を `authentik` namespace に置き、守る画面の Ingress は `<namespace>-<名前>@kubernetescrd`(既定は `authentik-forward-auth@kubernetescrd`)で参照する。守る画面を使えるのは、グループ `authentik_proxy_access_groups`(既定は `admins`)のどれかのメンバーだけ(グループが無い間は、誰も使えない)。内蔵のアウトポストが受け持つプロバイダーは、Blueprint の内容に置き換わる(画面で足したものは、次の適用で外れる)。
- Pod が受ける通信を、同じ namespace と Traefik に絞る(NetworkPolicy)。
- 外部(Cloudflare Tunnel)に公開するのは、インベントリの `cloudflared_hosts` に `authentik_host` があるとき。Tunnel を通るログイン(LAN から公開ホスト名で開いたものを含む)は、cloudflared の Pod の IP に見えるため、ログインの失敗の制限を掛けない(`authentik_login_failure_exempt_networks`。Cloudflare 側で絞る。[k3s_cloudflared](../k3s_cloudflared/README.md))。緊急用の `akadmin` も、外からログインできる。
- Google でログインできるようにする(`authentik_google_client_id` が空でないとき)。入れるのは、Authentik に作ってあるユーザーと、メールアドレスが一致する Google アカウントだけ。一致するユーザーがいないアカウントは拒否し、ユーザーを自動では作らない。Google でのログインでは、Authentik の MFA を求めない(Google の2段階認証に任せる)。
- Google の OAuth クライアント(ウェブアプリケーション)には、承認済みのリダイレクト URI として `https://<authentik_host>/source/oauth/callback/google/` を登録する。

## 管理しないもの

ユーザー、パスワード、グループ、グループの所属、アプリケーションを使えるグループの結びつけ、アプリケーションの表示設定(説明・アイコン・表示グループ・新しいタブで開くかなど)は、Authentik の状態として扱い、Ansible では管理しない。Authentik の画面で設定する。権限はグループに付け、ユーザーには直接付けない。OIDC のアプリケーションは、グループを結びつけるまで、Authentik のすべてのユーザーが使える(認証プロキシと SAML のアプリケーションは、上のとおり Blueprint がグループで絞る)。緊急用の管理者 `akadmin` は、初回の起動時に `vault/authentik/google.yml` のパスワードとトークンで作られる(2回目以降は変更されない)。Google でログインするユーザーは、メールアドレスを Google アカウントと同じにする。

Blueprint が宣言するアプリケーションの名前は、適用のたびに宣言の値に戻る。ほかの表示設定(起動 URL を含む)は、画面で変えた値が残る。

[障害復旧と復元試験](../../docs/recovery.md)に、認証停止時の管理経路、DB とファイルの復元、全損時の作業順をまとめている。
