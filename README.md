# rugbypicks

ラグビー選手名鑑サイト（Astro製）。リーグワン・海外リーグ・日本代表の選手/チーム情報と記事を掲載。

## ドキュメント
- 大幅刷新の設計・タスク: [docs/renewal/](docs/renewal/)（着手前に 00_MASTER_PLAN.md と 09_TASKS.md を読む）
- NC2026自動記事システム: [docs/nc2026/](docs/nc2026/)

## 開発
```sh
npm install
npm run dev      # 開発サーバー
npm run build    # 本番ビルド（dist/）
```

## データパイプライン
- `pipeline/` — スクレイピング→検証→data/master/ 書き込み（data/master/ は pipeline/ 以外から書き換え禁止）
- `data/legacy/`, `scripts/archive/legacy/` — 旧資産。読み取り参照のみ
- 自動更新: `.github/workflows/daily_update.yml`（毎日06:00 JST + 試合日23:30 JSTの軽量更新、workflow_dispatchで手動実行可）
  - `python3 -m pipeline.run --all` → `python3 -m pipeline.news_gen` → 成功時のみ commit & push、Discord通知（`DISCORD_WEBHOOK` Secret）
- 週次監査: `.github/workflows/weekly_audit.yml`（毎週月曜07:00 JST、workflow_dispatchで手動実行可）
  - `python3 -m pipeline.audit` でkana未設定リスト・null率・リンク切れ疑いをレポート化しArtifactとして保存。
    findingsがある週のみ `weekly-audit` ラベルでGitHub Issueを自動起票。実行結果は毎回Discordに通知。

## セキュリティ注意事項
- 認証情報はコードやドキュメントに直書きしない。`dispatch-issue.sh` と `dispatch_issue.py` は環境変数 `GITHUB_TOKEN` から読む。
- 過去に直書きしていた GitHub Personal Access Token は失効済み（2026-12-01）。Git の履歴には残るが、履歴の書き換えはしていない。
- 過去コミット `f368e4747` には `.github_token` が含まれる（現在は追跡外）。経緯は [Issue #1](https://github.com/darazuware/rugby-db/issues/1) 参照。
- `docs/NEWS_SYSTEM_SETUP.md` と過去の `archive/list_models.py` に直書きされていた Google APIキーは、現行ファイルからは除去した。履歴には残るため、Google側で失効・再発行すること。
- `.env` / `.github_token` は `.gitignore` 済み。Secrets は GitHub Actions の Secrets 機能を使い、コードや `.env` に書かない。
