# 障害復旧と復元試験

対象は [k3s の構成](design/k3s.md) と [Longhorn の日次バックアップ](../roles/k3s_longhorn/README.md)。作業開始時刻、最後に正常だった時刻、復元先、バックアップの識別子と取得時刻を記録する。秘密値や DB の内容を作業記録に含めない。

## 最初の切り分け

1. サーバーのコンソールまたは SSH で生存ノードに入り、次を確認する。開発 VM も停止している場合は、手元の別端末に復旧用のリポジトリと Vault の鍵を用意する。
   ```sh
   sudo k3s kubectl get nodes
   sudo k3s kubectl -n longhorn-system get volumes.longhorn.io
   sudo k3s kubectl -n longhorn-system get backups.longhorn.io
   sudo k3s kubectl get pvc -A
   sudo k3s kubectl get clusters.postgresql.cnpg.io -A
   ```
2. **1台の故障**では、生存ノードの API と対象ボリュームの健全性を確認し、[ノードの再参加](../roles/vm_k3s/README.md#注意)を優先する。VIP の不通だけで新規クラスタを作らない。正常なデータを古いバックアップで上書きしない。
3. **DB やファイルの破損**では、利用者からの書き込みとバックグラウンド処理を止め、元の PVC を保全する。復元先は別名で用意する。**過半数喪失**ではまず既存ノードを救出し、全損を確認してから再構築を選ぶ。
4. TrueNAS の NFS 共有とバックアップ一覧を確認する。直近の成功分がない、破損時点が不明、復元先の容量が足りない場合は、切り替えを保留する。

## Authentik が停止しているとき

Longhorn の通常の入口は Authentik を必要とする。管理者が生存ノード上で、ループバックに限って管理 UI を一時転送する。Kubernetes API と Longhorn 自体が動いていることが前提。

```sh
sudo k3s kubectl -n longhorn-system port-forward --address 127.0.0.1 service/longhorn-frontend 18080:80
```

管理端末で別の SSH 接続を開く。`<生存ノード>` は上のコマンドを実行したサーバーのアドレスに置き換える。

```sh
ssh -N -L 127.0.0.1:18080:127.0.0.1:18080 debian@<生存ノード>
```

管理端末のブラウザで `http://127.0.0.1:18080` を開く。UI 自体に認証がないため、信頼できる管理端末でのみ使う。復旧後は両方の転送を終了する。通常の Ingress や認証プロキシは変更しない。

## DB とファイルの復元

1. 元の PVC と PV、Longhorn ボリューム、バックアップの対応を確認する。Longhorn の Backup 画面から、障害前の成功分を**別名のボリューム**へ復元する。復元完了とレプリカの健全性を確認し、隔離した復元先で PV と PVC を作る。元の PV、PVC、名前空間を削除しない。[Longhorn の復元手順](https://longhorn.io/docs/1.13.0/snapshots-and-backups/backup-and-restore/restore-from-a-backup/)
2. PostgreSQL の場合、Longhorn の物理コピーは CloudNativePG のバックアップカタログには直接載らない。復元したコピーを、同じメジャー版・拡張・所有者・データディレクトリ配置の隔離した PostgreSQL で起動する。元の DB と同時に同じディスクをマウントしない。WAL の再生完了と接続、対象 DB・拡張・テーブル件数を確認する。WAL 不足や整合性エラーがあれば切り替えず、別の世代でやり直す。
3. 新しい専用の CloudNativePG クラスタを別の名前空間に用意し、アプリを接続する前に対象 DB を論理移行する。例として、復元した DB で `pg_dump -Fc <DB名>` の出力を保護された一時領域へ保存し、空の移行先に所有者ロールで `pg_restore --exit-on-error --single-transaction --no-owner -d <DB名> <ダンプ>` を行う。拡張の権限や既存オブジェクトとの競合を確認し、失敗時は空の移行先からやり直す。ダンプを Git やログに残さない。[CloudNativePG の論理移行](https://cloudnative-pg.io/docs/1.26/database_import/)
4. Authentik は元の秘密鍵と復元した DB を使い、管理者ログイン、グループの所属、OIDC と Longhorn への通常経路を確認する。空の DB への初期設定で既存ユーザーが戻ることはない。
5. ファイルを持つアプリは対応する復元済み PVC と DB を組み合わせ、バックアップ取得時と同じアプリの版で起動する。クライアントの同期と外部公開は止めたまま検証する。接続先と既存 PVC の参照を確認してから切り替える。元のデータは検証完了まで保持する。

## Nextcloud の更新前と復旧後

- 更新前に管理者がメンテナンスモードを有効にする。稼働中のアップロードと cron の完了を待ち、ほかの書き込み元も停止させる。Nextcloud のファイル用 PVC と `nextcloud-db` のボリュームをこの間に取得し、両方のバックアップ成功を確認して識別子を対で記録する。取得失敗時は更新を中止し、元のサービスの状態を確認してから運用を再開する。[Nextcloud のバックアップ](https://docs.nextcloud.com/server/stable/admin_manual/maintenance/backup.html)
- 日次バックアップはボリュームごとに順番に取得する。同日に取得しただけでは整合した組と判断できない。復旧時は設定・追加アプリ・ファイルと DB の対応を確認する。元の環境より古いバックアップでクライアントとの同期に影響が出る場合は、[復元手順](https://docs.nextcloud.com/server/stable/admin_manual/maintenance/restore.html)に沿って `occ maintenance:data-fingerprint` の要否を判断する。
- まず検証用の端末だけでログインし、既知ファイルの内容・共有・同期・カレンダーと cron を確認する。矛盾があれば利用を再開せず、前の整合した組に戻る。

## クラスタを失った場合

1. 旧ノードが再び通信しないよう隔離する。TrueNAS、管理ネットワーク、実行端末、復旧する時点のコードと Vault を確保する。検証環境から本番の DNS・Tunnel・外部 API・バックアップ保存先へ書き込ませない。
2. [Proxmox の前提](../playbooks/pve/README.md)を確認し、VM、[参加トークンと先頭サーバー](../playbooks/utils/README.md#k3s_cluster_tokenyml)、ほかのサーバーの順に再構築する。旧クラスタの API トークンと CA は新しい API に使えない。暗号化した旧ファイルを保全し、復旧用の作業コピーで旧 API トークンを外して [API 認証の作成](../playbooks/utils/README.md#k3s_tokenyml)を行う。
3. [導入順](../playbooks/k3s/README.md#実行の順序)に従って MetalLB、証明書、Longhorn、CloudNativePG を準備する。試験用は本番の ACME や DNS を使わない。復元元には保存先の複製を使い、世代整理で元のバックアップを消さない。
4. 上記の一時転送を使って Authentik の DB を先に復元する。アプリの通常適用で空の DB や PVC を作る前に、復元したデータへの接続先を確かめる。認証、各アプリ、最後に外部公開の順で戻す。

## 隔離した環境での試験記録

| 項目 | 記録する内容 |
| --- | --- |
| 開始条件 | 障害の種類、対象の版、開始時刻、最後の正常なデータの時刻 |
| 復元元 | 成功したバックアップの識別子、取得時刻、復元先と元環境の分離 |
| 合格条件 | DB の件数、既知ファイルの照合、認証、同期、通常経路の動作、転送の終了 |
| 結果 | 利用再開時刻、所要時間、戻せなかった期間、問題と再試験項目 |
