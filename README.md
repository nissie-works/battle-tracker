# battle-tracker

Who Wins? Arena のバトル動画の記録ページ。shorts-factory の Buffer metrics 更新完了イベントを受けて GitHub Actions が同期し、GitHub Pages を更新する。毎朝の schedule はイベント連携に失敗した場合のフォールバック。

- `index.html` … ページ本体(見るだけ)
- `data/videos.json` … 取り込み結果(自動更新、手で編集しない)
- `data/overrides.json` … 手で足すメモ・中止(archived)・投稿日時の上書き
- `scripts/sync.py` … 動画Release・Buffer metricsの取り込み処理
- `tests/test_sync.py` … metrics鮮度・照合・巻き戻り防止のテスト
- Secret `SF_TOKEN` … shorts-factory を読むトークン(Contents: read-only)

## 同期仕様

- `repository_dispatch` の event type `buffer-metrics-updated` で同期を起動する。
- 毎朝の schedule と `workflow_dispatch` はフォールバックとして維持する。
- shorts-factory から送るfine-grained PATは、GitHubのrepository_dispatch API要件に合わせてbattle-trackerリポジトリのみの `Contents: write` とする（`Actions: write` ではない）。有効期限を設定してSecretで管理する。
- `metrics.json.fetched_at` が24時間以内の場合だけ数字を適用する。古い・不正なデータでは動画情報のみ更新する。
- 投稿の照合は service別の `buffer_post_ids` を優先し、初回だけ完全一致タイトルで一意に照合する。部分一致や複数候補は適用しない。
- 投稿済み判定は Buffer の `due_at` を使う。投稿別 `metrics_updated_at` が欠けていてもfreshな数字は適用するが、時刻は更新しない。
- `data/videos.json` には動画更新時刻とmetrics取得時刻・鮮度状態を別々に保存する。
