# k3s_kubernetes_mcp

Kubernetes MCP Server(`containers/kubernetes-mcp-server`)を公式の OCI チャート(`oci://ghcr.io/containers/charts/kubernetes-mcp-server`)で k3s に置く。設計は [docs/design/k3s.md](../../docs/design/k3s.md) と [docs/design/hermes.md](../../docs/design/hermes.md)。

## 使い方

`playbooks/k3s/kubernetes_mcp.yml` から使う([playbooks/k3s/README.md](../../playbooks/k3s/README.md))。変数の一覧は `ansible-doc -t role k3s_kubernetes_mcp` と `defaults/main.yml`。

前提:

- k3s が動いていて、`vault/k3s/api.yml` がある。
- `inventory/group_vars/k3s.yml` の `helm_network_policies` に `kubernetes-mcp`(`litellm` を許可)が宣言されている。

## 処理の流れ

[k3s](../k3s/README.md) ロールを呼び、ClusterIP の Service、Deployment、ServiceAccount、`kubernetes_mcp_cluster_role`(既定は `cluster-admin`)への ClusterRoleBinding、および受信を絞る NetworkPolicy を適用する。Ingress は作らず、クラスタ内の `http://kubernetes-mcp.kubernetes-mcp.svc.cluster.local:8080/mcp`(Streamable HTTP)から LiteLLM のみが接続する。

## LiteLLM への登録

Pod の起動後、LiteLLM の管理画面または管理 API で MCP サーバー `k3s` を登録し、`HermesAgent` の仮想キーに許可する([k3s_litellm](../k3s_litellm/README.md))。

- URL: `http://kubernetes-mcp.kubernetes-mcp.svc.cluster.local:8080/mcp`
- トランスポート: `http`
- 認証方式: `none`(クラスタ内通信のみ・NetworkPolicy で `litellm` namespace からのみに制限)
- アイコン: `https://cdn.jsdelivr.net/gh/homarr-labs/dashboard-icons/svg/k3s.svg`

## 注意

- 既定では ServiceAccount に `cluster-admin` を結びつける。全 namespace の Pod の追加・削除・設定変更だけでなく Secret の読み取りやクラスタ基盤の変更も行える。
- このリポジトリの k3s は Kubernetes の監査ログを有効にしていないため、実行の前後で LiteLLM の利用履歴と対象リソースの状態を突き合わせる([k3s_litellm の確認手順](../k3s_litellm/README.md#hermes-の操作を確認する))。
- 状態(PVC や DB)は持たない。
