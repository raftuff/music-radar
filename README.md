# MUSIC RADAR — GitHub Pages 静的移行版

既存の ALBUM EXPLORER — 2026 の公開版ソース（バージョン35）を静的サイトへ移行。既存デザインと登録作品を維持しています。旧サイトを変更・停止するものではありません。

初回のAPI補完結果（2026-12-24）：21リスト、延べ801件、500作品。補完前の不足60作品のうち27作品を解消し、33作品を unmatched.csv に収録しました。

## 公開方法（自動取得も使う場合）

1. GitHubで新規リポジトリ（例: music-radar）を作成します。
2. ZIPを展開し、**中身をすべて**リポジトリのルート（mainブランチ）に置きます。隠しファイル `.github` と `.nojekyll` も必要です。
3. Settings → Pages → Build and deployment → Source を **GitHub Actions** に設定します。
4. Actions → Update metadata and deploy MUSIC RADAR → Run workflow を実行します。初回は許可設定が必要な場合があります。リポジトリ設定で Actions の書き込み権限が許可されていることを確認してください。
5. 更新・デプロイが完了すると公開URL（例: https://ユーザー名.github.io/music-radar/）で閲覧できます。

以後、mainの `data/lists/` か `data/weekly/` を更新しpushすると、自動でメタデータを取得し、結果をコミットした上でPagesへデプロイします。ブランチ保護などでbotのpushが禁止されている場合はローカル取得方式を使用してください。同時編集時は最新mainを取得してから更新してください。

公開ページは `scripts/build.py` が生成します。生成先の `_site/` はリポジトリに含めません。Settings → Pages の「Deploy from a branch」では表示できないため、必ず **GitHub Actions** を選んでください。

Appleへの検索は、`data/lists/`、`data/weekly/`、`enrich_albums.py`、`catalog.py` のいずれかを変更したときと手動実行のときだけ行います。

## ファイル構成

- `templates/`：ページのひな形（`base.html` が全ページ共通、`top.html` がトップ、`albums.html` と `albums_header.html` が年別・新譜のページ）
- `data/site.json`：サイト名、公開URL、説明文、媒体の説明と分類（`mediaGroups`）、ジャンルの英語名とURL（`genres`）、トップに出す年間ベストの年（`annualYear`）
- `data/site.json` の `contact`：Aboutページに載せるメールアドレス。自動収集を避けるため `@` は `[アットマーク]` と書きます。空にすると問い合わせ欄を出しません
- `data/site.json` の `analyticsId`：Google アナリティクス（GA4）の測定ID（`G-` で始まるもの）。空にすると、計測タグとAboutページの説明の両方が消えます。公開サイト以外（手元での確認など）では計測しません。自分のアクセスを除くには、使うブラウザごとに `https://raftuff.github.io/music-radar/?ga=off` を一度開きます（`?ga=on` で戻せます）
- `templates/header_nav.html`、`templates/site_footer.html`：全ページ共通の案内。`templates/about.html`：Aboutページ
- `share.png`：SNSなどで共有したときの画像（1200×630。プレイリストはジャケットを使用）
- `data/lists/2026.json`：年間ベスト（年ごとに1ファイル。`/2026/` に表示）
- `data/weekly/2026.json`：毎週の新譜（年ごとに1ファイル。週ごとに `/new/YYYY-MM-DD/` に表示）
- `data/works.json`：作品ごとのジャンルと紹介文（全年共通）
- `scripts/build.py`：ひな形とデータから公開ページと `sitemap.xml` を `_site/` に生成
- `data/playlists/`、`images/playlists/`：個人プレイリストの曲順とジャケット
- `scripts/import_playlist.py`：Apple Musicの公開プレイリストから曲順の下書きを作成
- `style.css`：既存デザイン（`playlists.css` と `playlist.js` はプレイリストのページ用）
- `background.webp`・`background-phone.webp`：トップページだけの背景（粒子の質感のある暗い波。動きなし）。差し替えたら `style.css` の `?v=` の数字を上げます
- `hero-grain.webp`：トップ以外の一覧ページの見出し背景（無彩色の粒子）。`style.css` でライムを掛けて、全ページでこの1枚を共用します。差し替えたら `?v=` の数字を上げます
- `app.js`：検索・絞り込み・評価などの画面ロジック
- `scripts/albums.py`：トップ・年別・媒体別・ジャンル別・新譜のページ作成と、選出媒体数の集計
- `scripts/catalog.py`：年ごとのリストの読み書きと、IDや年の誤りの検出
- `scripts/enrich_albums.py`：iTunes Search APIによる補完
- `unmatched.csv`：ジャケットかApple Music直接リンクが不足している作品（1作品1行）
- `fonts/`：既存フォントとライセンス
- `.github/workflows/music-radar.yml`：自動取得・GitHub Pages公開のGitHub Actions設定

## アルバムを追加する

`data/lists/年.json` の `lists` 内で対象リストの `rows` に最小限の情報を追加する。既存の作品を追加する場合は、できるだけ既存のidを使ってください。

```json
{
  "artist": "Artist Name",
  "album": "Album Title",
  "rank": 1
}
```

- rankは媒体内順位。省略時は行順から付与。
- 新規作品は安定したIDが生成されます。後から検索に成功しても変わりません。同じIDの作品は評価やジャケット情報を共有します。
- `genre`、`artistInfo`、`albumInfo`、`cover`、`url`、`service` は手動でも設定できます。
- 新譜は `data/weekly/年.json` に、既存リストの形式（kind: weekly、id: weekly-YYYY-MM-DD、label、title、rows）に沿って追加します。1週ごとに `/new/YYYY-MM-DD/` ができ、`/new/` は最新の週を表示します。以前の `/new/?list=weekly-…` は各週のページへ移動します。
- 複数媒体から集める週（Weekly Picks）は、各作品に `picks`（`publisher`・`series`・`url`）を付けます。同じ作品は1行にまとめ、媒体を並べます。`releaseDate`（YYYY-MM-DD）と、「再発」などを示す `releaseNote` は任意です。
- `python3 scripts/weekly_picks.py 2027-01-02 newsletter.json` で、その土曜日で終わる1週の下書きを作れます。Stereogum・NPR Music・Bandcamp Dailyのフィードを読み、Apple Musicと照合します。newsletter.jsonはPitchforkの週間メルマガの作品（`artist`・`album`・`url`）で、メルマガがない週は `[]` にします。ジャンルは手で付け、「要確認」に出た作品を確かめます。
- TOPの「Weekly Picks」は、最新週の日付・作品数・先頭5枚のジャケット（スマホは3枚）を自動で表示します。ジャケットを押すと、`/new/` のその作品へ移動します（年間ベストのジャケットは例示だけで、リンクはありません）。年間ベストの年・媒体数・作品数と、年別プレイリストの新しい5枚（スマホは3枚）も、データから自動で入ります。
- Weekly Picksの週には、リストに `lead`（冒頭の「この週の特徴」）、`picks` の各項目に `reason`（評価・選出理由）と `reasonFrom`（「Pitchforkのレビューより」など、理由を読み取った先）、各作品に `artistNote`・`albumNote`（人物・作品の紹介）と `noteSources`（参照先の `name`・`url`。紹介文があるときは必須）を付けられます。これらは週別ページだけに表示され、年間ページは `data/works.json` の短い紹介文のままです。`lead` にその週にない媒体名やジャンル名があるか、200字を超えると、生成が止まります。
- リストに `"draft": true` を付けた週は公開されません。`python3 scripts/build.py --drafts` で手元だけに表示し、確認後にこの行を消します。
- 年間リストの媒体情報や作品紹介に必要なメタデータは、現行の構造を維持してください。

## 新しい年を追加する

1. `data/lists/2027.json` を作ります。リストのIDは `guardian-2027` のように、必ず最後に年を付けます。Pitchforkの総合は `overall-2027`、ジャンル別は `rap-2027` などとします。

   ```json
   {
     "year": 2027,
     "lists": [
       {
         "id": "guardian-2027", "label": "The Guardian", "publisher": "The Guardian", "kind": "annual",
         "title": "The 50 Best Albums of 2027", "sourceUrl": "https://…", "ranked": true, "note": "",
         "rows": [{ "artist": "Artist Name", "album": "Album Title", "rank": 1 }]
       }
     ]
   }
   ```

2. `python3 scripts/enrich_albums.py --offline` で作品IDを付け、`python3 scripts/build.py` で生成します。`/2027/` と、年を切り替えるリンクが自動でできます。ジャンルと紹介文は `data/works.json` に作品IDごとに書きます。
3. トップを2027年に切り替えるときは、`data/site.json` の `annualYear` を `2027` にします。変えるまで、トップの年間ベストとヘッダーのリンクは2026年のままです。
   トップの「掲載作品の一例」は、`topAlbums` に年ごとの作品IDを並べて選びます。その年の指定がなければ、選出媒体数の多い5作品を自動で表示します。

- ページは自動で分かれます：`/2027/guardian/`（媒体別。リストのIDから年を除いた名前。Pitchforkは `pitchfork` と `pitchfork-rap` など）、`/2027/genre/hip-hop/`、`/2027/consensus/`、`/2027/albums/`。
- 新しいジャンルを使うときは、`data/site.json` の `genres` に英語名（`label`）とURL用の名前（`slug`）を足します。公開後の `slug` は変えないでください。
- 10作品未満のジャンルのページは、作られますが検索エンジンの対象から外れます。
- ジャンル別と複数媒体選出の集計は年ごとに分かれます。視聴記録は作品ごとなので、年をまたいで共通です。
- 補足（`note`）をページ下部に表示するリストには `"showNote": true` を付けます。
- 同じ順位に複数の作品があるときなど、一覧のすぐ上で説明したいことは `topNote` に書きます。
- `/?list=guardian` のような以前の共有URLは、`/2026/guardian/` や `/new/` の同じリストへ自動で移動します。2026年のリストのIDは変えないでください。

## プレイリストを追加する

```sh
python3 scripts/import_playlist.py 2023 https://music.apple.com/jp/playlist/2023/pl.u-4m1GCmVBz0p
```

1. 上のコマンドで `data/playlists/2023.json` とジャケット画像が下書きとして保存されます。2016年と2017年の混合は `2016-2017` と指定します。
2. `python3 scripts/build.py --drafts` で生成し、曲数・曲順をミュージックアプリと照合します。配信終了などでApple Musicのページに出ない曲は、手で書き足します（`no` は1からの連番、`appleId` は省略可）。
3. 確認できたら `verifiedAt` に確認日（例：`"2027-01-10"`）を入れます。`null` の間は公開されません。

- 保存した曲順は自動で並べ替えも上書きもしません。同じコマンドを再実行すると、Apple Musicとの差分だけを表示します。
- 各曲のジャケットはApple Musicの画像へのリンク（`artwork`）です。保存済みのファイルに足りない分は、コマンドの末尾に `--fill-artwork` を付けると補えます。画像が表示されなくなっても、曲情報は残ります。
- ジャケットを差し替えるときは、正方形のJPEGを `images/playlists/2023.jpg`（1200px）と `2023-600.jpg`（600px）に置きます。

## 自動補完（AIトークン消費なし）

Python 3.9以降、標準ライブラリのみ。APIキーやApple Musicの契約は不要。
リポジトリのルートで以下を実行します。

```sh
python3 scripts/enrich_albums.py
```

- 既存ID・既存の直接リンク、ジャケット、順位、紹介文、ジャンルを優先し、欠けている値を補います。
- 同じ作品IDの情報を媒体間で共有。日本ストアを対象に、既存のApple IDがあればまずLookup API、なければアーティスト名＋アルバム名でSearch APIを使用します。
- 大文字小文字・一般的な記号・末尾の「- EP」「- Single」の違いを正規化します。複数候補、別作品、既存IDの不一致は自動採用しません。
- Apple Musicの直接URLが見つかった場合は主リンクに設定し、従来の別配信・販売先を残します。API由来の画像URLのみ保存し、画像本体も音源もダウンロードしません。
- 連続APIリクエストは約3.2秒以上間隔を空け、失敗時は再試行します。途中経過を順次保存します。
- Apple MusicのURLは日本のiTunes Storeのコレクション情報に基づきます。サブスクリプションでの再生可否は保証できません。
- API取得画像の公開利用時はAppleのプロモーション素材利用条件を確認し、適切なストアへのリンク・バッジを設けてください。既存ジャケットの公開利用条件も確認してください。
  - https://developer.apple.com/library/archive/documentation/AudioVideo/Conceptual/iTuneSearchAPI/

ジャケットが登録済みなのに表示されない作品も含めて補完する場合：
```sh
python3 scripts/enrich_albums.py --only-list boomkat --refresh-artwork
```

全媒体でAppleのフォールバック画像を補う場合（時間がかかります）：
```sh
python3 scripts/enrich_albums.py --refresh-artwork
```

APIを使わず不足分を一覧化する場合：
```sh
python3 scripts/enrich_albums.py --offline
```

`unmatched.csv` の reason：
- no_exact_match: 一致候補なし
- multiple_matches: 複数の版・候補が一致
- existing_apple_id_conflict: 既存のApple IDと異なるため自動変更を保留
- no_artwork: 一致したが画像なし
- api_error: 通信等のエラー（再実行で再試行）
- not_checked: API未実行・対象外・中断時の未処理

掲載候補が曖昧な作品は手動で正しいURLを入力します。再実行すると、解消済みの作品は一覧から除外されます。

## Apple Musicのリンク切れチェック（月1回・自動）

毎月1日に `.github/workflows/check-links.yml` が全Apple Musicリンクを確認し、結果を `link_check.md` に保存します。リンク切れがあるとIssueを作成して知らせます。リストのデータは自動変更しません。
正しいURLが分かったら、`data/lists/` か `data/weekly/` の該当作品の `url` を差し替えてください（`id` は視聴記録との紐づけに使うため変更しない）。

手動実行：Actions → Check Apple Music links → Run workflow。ローカルでは次のコマンドです。

```sh
python3 scripts/check_links.py
```

## ローカル閲覧

```sh
python3 scripts/build.py
python3 -m http.server 8000 -d _site
```

ブラウザで http://localhost:8000/ を開きます。ファイルを変更したら `build.py` を再実行してください。HTMLをfile://で直接開く方法は非対応です。

## 移行で変わること

- 既存の年間・週間リスト、媒体別、ジャンル別、全作品・複数媒体選出ランキング、検索・ソート・視聴済み・お気に入り・評価・進捗、共有URL・記録のJSON入出力、モバイルナビを維持します。
- Cloudflare Worker/D1の動的週次登録APIとChatGPTへの専用連携（MCP）は静的GitHub Pagesへ移せません。代わりに `data/` のJSONの編集＋Python/GitHub Actionsでデータを更新します。
- 視聴記録はブラウザのlocalStorage（キー：`music-radar-v1`）に保存します。サイト構造の改修時に新しく始めたため、それ以前の記録は自動では引き継ぎません。別端末への自動同期はありません。
- ジャケット画像の表示は各提供元の応答に依存します。
- 見た目は旧サイト（ALBUM EXPLORER）を維持し、サイト名はMUSIC RADARに統一しています。「記録を書き出す」で保存した現行形式（version 2）のJSONは読み込めます。
