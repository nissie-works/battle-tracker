# battle-tracker

Who Wins? Arena のバトル動画の記録ページ。毎朝7:47(JST)に GitHub Actions が
shorts-factory の Release と Buffer の数字を取り込み、GitHub Pages を更新する。

- `index.html` … ページ本体(見るだけ)
- `data/videos.json` … 取り込み結果(自動更新、手で編集しない)
- `data/overrides.json` … 手で足すメモ・中止(archived)・投稿日時の上書き
- `scripts/sync.py` … 取り込み処理
- Secret `SF_TOKEN` … shorts-factory を読むトークン(Contents: read-only)
