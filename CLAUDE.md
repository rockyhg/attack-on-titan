# 進撃の巨人 Wiki — Schema

LLMエージェントがWikiを構築・維持するためのルールブック。すべての操作はこれに従う。

## 運用方針

**Wikiの完成を最優先とする。** エージェントが原作知識を持たない体での進行（初見ロールプレイ、ネタバレへの演出的配慮）は行わない。

- **一次ソース**: ユーザーが提供するコミック（`raw/chapters/`、PDF/テキスト）。本文の事実記述は取り込み済みの話に出典 `(chNNN)` を持つものだけを書く
- **既有知識の使い方**: 固有名詞の表記確認、PDF読み取りの補正、リンク・関係性の整合チェック、伏線の検出に積極的に使う。未取り込みの話の内容を事実として本文に書くことには使わない
- **食い違いの扱い**: 一次ソースと既有知識が食い違ったら一次ソースを優先し、疑義があれば注記する
- **伏線注記**: 後の展開を知っている前提で「（※後の話で回収）」程度の注記は可。詳細は回収話を取り込んだ時点で正式に記載する
- **ページ名は最終的な正式名称**: 初出時に名前不明・別名で登場するキャラ等も、既有知識で正式名称が分かるなら最初からその名でページを作る（例: 「教官」ではなく「キース・シャーディス」）。初出時の呼称は `aliases` と本文に記録する。作中で最後まで名前が判明しない人物のみ記述的な仮名を使う

## ディレクトリ構造

```
attack-on-titan/
├── CLAUDE.md, index.md, log.md, timeline.md
├── wiki/{characters,locations,factions,events,themes,items,synthesis}/
├── wiki/assets/             # 図版（自作の模式図のみ。詳細は「図版規約」）
├── summaries/chNNN.md       # 各話要約（Ingest単位）
└── raw/{chapters,interviews,analysis}/   # 生ソース（PDF/テキスト、読み取り専用）
```

## ガードレール（厳守）

1. `raw/` 内のファイルは**絶対に変更しない**
2. `attack-on-titan/` 外のファイルは**絶対に変更しない**
3. Wiki内のテキストはすべて**日本語**
4. ファイル名は日本語可（リンクの表示名と一致させるため）
5. 既存ページは**追記・修正**で対応（全面書き換えしない）
6. `raw/` から切り出した画像を `wiki/` 以下に置かない（リポジトリは公開されている。詳細は「図版規約」）

## OKF準拠

このWikiは [Open Knowledge Format (OKF)](https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md) v0.3 に適合させる。リポジトリ直下がバンドルのルートで、`index.md` のフロントマターに `okf_version: "0.3"` を宣言している。適合は `scripts/lint.py` の「OKF不適合」で検査する。

- **コンセプト**: フロントマターに `type` を持つ `.md`（`wiki/`・`summaries/` の各ページと `timeline.md`）。`CLAUDE.md`・`prompt.md`・`wiki/assets/README.md` はフロントマターを持たせず、コンセプトにしない
- **予約ファイル**: `index.md` と `log.md` はどの階層でもページ名に使わない。書式は「ファイル形式」に従う
- **OKFが定義するキー**は OKF の意味でのみ使う: `type` / `title` / `description` / `resource` / `tags` / `sources` / `usage_window` / `generated` / `verified` / `status` / `superseded_by` / `stale_after`
  - `status` は `draft` / `stable` / `deprecated` 専用で、それ以外の値を書くとOKF対応ツールに「現行でない」ページとして扱われる。作中での生死・存続は `x-aot-status` に書く
- **独自キーを新設するとき**は `x-aot-<名前>` とする（OKFは将来も `x-` で始まるキーを定義しない）。既存の独自キー（`aliases`、`spoiler_scope` など）はそのまま使う
- **フロントマター**: ファイルの1行目を `---` にする。同じキーを重複させない。既存ファイルを直すときは、変更しない値を書き換えない
- **リンク**: 標準Markdownリンクのみ（「リンク規約」）。ファイル名に空白を含む場合はリンク先の空白を `%20` と書く

## 共通フロントマター規約

すべてのPage Typeで使う共通フィールド:

- `type`: `character` / `location` / `faction` / `event` / `theme` / `item` / `summary` / `synthesis`
- `name`: ページの正式名称
- `description`: 1文の要約。`index.md` の該当行の説明文と同じ文にする（行末の登場範囲 `(ch001-)` は含めない）。どちらかを直したら、もう一方も同時に直す
- `aliases`: 別名・二つ名（配列）
- `first_appearance`: 初登場話 (`ch001` 形式)
- `spoiler_scope`: ページ内で最もネタバレ度の高い情報の初出話数（Themeは原則 `complete`）。Queryの範囲指定（「chNNNまで」）のフィルタとして使う
- 本文中のリンクは標準Markdown形式（詳細は「リンク規約」）。フロントマター内はリンク記法を使わず素のパス（例: `characters/エレン・イェーガー`）

## Page Types

### Character

```yaml
---
type: character
name: ""
description: ""
aliases: []
affiliation: []           # 所属組織（最新）
x-aot-status: alive       # alive / deceased / unknown
first_appearance: ch001
last_appearance: null
spoiler_scope: ch001
related_characters:
  - {name: "", relation: ""}   # 親子, 幼馴染, 上官, 宿敵, etc.
key_events: []            # events/xxx（素のパス）
themes: []                # themes/xxx（素のパス）
---
```

本文: **概要**（1-2文） / **経歴**（話数順、各段落冒頭に `(ch0XX)` で出典明記。登場が複数アークにわたる場合はアークごとに `###` 見出しで区切る） / **人物像**（性格・動機・信念） / **関係性**（フロントマターより詳しく） / **考察**（synthesis由来ならその旨記載）

### Location

```yaml
---
type: location
name: ""
description: ""
aliases: []
region: ""                # 壁内, マーレ, etc.
first_appearance: ch001
spoiler_scope: ch001
related_locations: []
key_events: []
---
```

本文: **概要** / **地理・構造** / **歴史**（時系列） / **関連**（位置関係・政治的関係）

### Faction

```yaml
---
type: faction
name: ""
description: ""
aliases: []
leader: ""                # characters/xxx（素のパス）
members: []
x-aot-status: active      # active / dissolved / reformed
first_appearance: ch001
spoiler_scope: ch001
goals: ""                 # 1文
---
```

本文: **概要** / **構成員**（役職付き） / **活動歴**（時系列） / **他勢力との関係**

### Event

```yaml
---
type: event
name: ""
description: ""
in_story_date: ""         # 845年, etc.
chapters: []              # [ch005, ch006, ch007]
location: ""              # locations/xxx（素のパス）
participants: []          # characters/xxx（素のパス）
spoiler_scope: ch005
outcome: ""               # 1文
---
```

本文: **概要**（1-2文） / **背景** / **経過**（時系列） / **結果と影響**（直後＋長期） / **関連する伏線**

### Theme

```yaml
---
type: theme
name: ""
description: ""
related_characters: []
related_events: []
spoiler_scope: complete   # 原則として全巻読了前提
---
```

本文: **概要**（定義） / **作品での表現** / **キャラクターとの関連** / **考察**

### Item

```yaml
---
type: item
name: ""
description: ""
aliases: []
category: ""              # 兵器 / 巨人の力 / 技術 / 制度 / 概念・文化 / 民族 のいずれか
holders: []               # 巨人の力のみ: 歴代保持者（characters/xxx 素のパス、判明順）
first_appearance: ch001
spoiler_scope: ch001
---
```

本文: **概要** / **機能・仕組み** / **歴史・変遷**

- **作戦**（ウォール・マリア奪還作戦など）はitemではなくEventとして作る
- **九つの巨人**は正体不明の登場時点からitemページを作る（ページ名は「鎧の巨人」等の正式名称）。保持者が判明した話を取り込んだら `holders` を更新し、キャラページと相互リンクする

### Summary

```yaml
---
type: summary
chapter: 1
volume: 1                 # 収録巻（単行本の巻数）
title: ""                 # サブタイトル
description: ""
arc: ""                   # 所属アーク（「アーク一覧」の正典名称を使う）
spoiler_scope: ch001
new_characters: []
new_locations: []
key_events: []
---
```

本文: **あらすじ**（3-5文） / **重要な出来事**（箇条書き） / **新情報**（初出設定・事実） / **伏線**（張られた／回収された）

- 伏線の各項目は末尾に出典を付ける。**張られた伏線**は `(chNNN)`、**回収された伏線**は `(chNNN → chMMM)`（張られた話 → 回収した話）。同話内で回収した場合も `(chNNN → chNNN)` と書く。張られた話が複数話にまたがる場合は `(chNNN-chMMM → chLLL)`
- この書式をLintの「伏線の棚卸し」が差分の手がかりに使う。該当がない場合は見出しごと省略せず `なし` と書く
- `volume` は収録巻。特別編は収録された巻に属する（例: `ch009.5` は3巻、`ch018.5` は5巻）。巻の話数構成は Ingest 時に PDF の目次と照合して確定し、`log.md` に記録する

### Synthesis

```yaml
---
type: synthesis
name: ""
description: ""
topic: ""                 # 対象（キャラ、テーマ、謎、比較軸など）
related_pages: []         # 素のパス
spoiler_scope: complete
---
```

本文: **問い**（何を考察するか） / **分析**（出典話数付き） / **結論**

Queryで生成した有用な回答の保存先、および複数ページを横断する考察の置き場。

## アーク一覧（正典）

summaries の `arc` と経歴のアーク見出しには、必ずこの名称を使う（表記ゆれ禁止）。話数境界は目安であり、取り込み時にPDFの実際の内容に合わせて確定する。

1. シガンシナ陥落編（ch001-002）
2. 訓練兵団編（ch003-004、特別編ch009.5）
3. トロスト区攻防戦編（ch005-018）
4. 女型の巨人編（ch019-034、特別編ch018.5）
5. ウォール・ローゼ侵攻編（ch035-050）
6. 王政編（ch051-070）
7. ウォール・マリア奪還編（ch071-090）
8. マーレ編（ch091-106）
9. パラディ島決戦編（ch107-139）

## 操作ワークフロー

### Ingest（話を取り込む）

1話ずつでも複数話（巻単位）まとめてでもよい。PDFの場合は該当範囲の全ページを読んでから作業する。

1. `raw/chapters/` の該当話を読む
2. 既有知識と照合し、固有名詞・出来事の読み取りを確定する（食い違いは一次ソース優先）
3. `summaries/chNNN.md` を作成（1話につき1ファイル）
4. **新規ページ作成**: 初登場のキャラ・場所・勢力・アイテム
5. **既存ページ更新**: 経歴に追記、関係性更新（AのページにBを書いたら、必ずBのページにもAを同時に書く）
6. **Eventページ**: 重要事件があれば作成
7. **timeline.md** に時系列順で挿入
8. 影響を受けたページの `spoiler_scope` を更新
9. `index.md` に新規ページ追加（説明文はページの `description` と同じ文）
10. `log.md` に追記（当日の日付見出しの下。書式は「ファイル形式」）

ページ作成は質問を挟まず一気に行う。複数話をまとめて取り込む場合も、summariesは話単位で分割し、経歴・timelineの出典話数を正確に付ける。

### Query（質問への回答）

1. `index.md` で関連ページ特定 → 該当ページを読む
2. 出典へのMarkdownリンク込みで回答
3. 有用な回答は `synthesis/` への昇格を提案
4. ユーザーが「chNNNまで」と指定したら、`spoiler_scope` がそれ以下のページのみ参照

### Lint（定期メンテ）

チェック項目:
- **Orphan**: index.mdに載るが他ページからリンクされていない
- **リンク切れ**: 存在しないファイルへのリンク
- **spoiler_scope不整合**: 参照先より小さい（ネタバレ漏れ）
- **空ページ**: 本文なし
- **Timeline抜け**: Eventページがあるのにtimeline.md未記載
- **片方向リンク**: A→Bがあるが B→A がない
- **未作成ページ候補**: 本文中で複数回言及されているが独立ページなし
- **OKF適合**: `index.md` の `okf_version`、`log.md` の見出し書式、予約キー `status` の誤用、`index.md` の説明文と `description` の不一致

## ファイル形式

### index.md

先頭のフロントマターはバンドル全体のメタデータ（`okf_version` / `title` / `description`）で、Ingestでは書き換えない。

本文はカテゴリ別（Characters / Locations / Factions / Events / Themes / Items / Summaries）に1行ずつ。説明文はページの `description` と同じ文にし、登場範囲を付ける場合は行末に `(chNNN-)` の形で置く:
`- [エレン・イェーガー](wiki/characters/エレン・イェーガー.md) — 主人公。調査兵団→イェーガー派 (ch001-)`

### log.md（追加のみ・新しい順）

OKFの書式に従う。フロントマターは置かない。`## ` 見出しは日付（`YYYY-MM-DD`）だけにし、**新しい日付を上**に置く。操作は日付見出しの下に `### 操作種別 | 対象` で書き、同じ日付の中でも新しい操作を上に置く。操作の中で小見出しが要るときは `####` を使う。過去の記録は書き換えない。

```markdown
## YYYY-MM-DD

### ingest | chNNN「サブタイトル」
- 新規作成: characters/xxx, locations/yyy
- Index更新, Timeline更新
```

### timeline.md

先頭のフロントマター（`type: timeline` / `title` / `description`）は書き換えない。本文は作品内の年代見出し（## 845年）の下に時系列順:
`- [シガンシナ陥落](wiki/events/シガンシナ陥落.md) — 超大型巨人出現 (ch001-002)`

## リンク規約

GitHub等の一般的なMarkdownビューアでもそのまま閲覧できるよう、リンクはすべて標準Markdown形式で書く。Obsidianのwikilink（`[[xxx]]`）は使わない。

- 形式: `[表示名](相対パス.md)` — 相対パスは**記述元ファイルの場所**を起点にする
  - `wiki/*/` 内のページから: `[ミカサ](../characters/ミカサ・アッカーマン.md)`
  - `summaries/` から: `[エレン](../wiki/characters/エレン・イェーガー.md)`
  - ルート直下（index.md, timeline.md）から: `[エレン](wiki/characters/エレン・イェーガー.md)`
- フロントマター内はリンク記法を使わず素のパスで書く（例: `characters/エレン・イェーガー`）
- 存在しないページへのリンクは張らず、本文中に `(※要ページ作成: xxx)` と注記
- Ingest時にリンク先ファイルの存在を確認してから張る

## 図版規約

テキストでは伝わりにくい空間・時系列の情報（区の位置関係、壁の構造、勢力の系譜など）は図版にしてよい。

- **自作の模式図のみ置く。** コミックのページを切り出した画像は置かない。リポジトリは公開されており（GitHub Pages でサイトも公開している）、`raw/` をまるごと `.gitignore` しているのは一次ソースを公開しないためである。ファイル形式を変えてもこの判断は変わらない
- 置き場は `wiki/assets/`。ファイル名は日本語可（例: `wiki/assets/壁内の区の位置関係.svg`）
- 形式は **SVG** を使う。テキスト差分が読め、拡大に強く、GitHub・Obsidian・GitHub Pages のいずれでもそのまま表示される。Mermaidは GitHub と Obsidian では描画されるが **GitHub Pages では描画されない**ため使わない
- SVG内の文字は日本語で書く
- 図にしてよいのは**取り込み済みの話に出典を持つ情報だけ**。出典 `(chNNN)` はキャプションに必ず付ける
- 本文からの参照は標準Markdownの画像記法。相対パスは**記述元ファイルの場所**を起点にする（リンク規約と同じ）
  - `wiki/*/` 内のページから: `![壁内の区の位置関係](../assets/壁内の区の位置関係.svg)`
  - `summaries/` から: `![壁内の区の位置関係](../wiki/assets/壁内の区の位置関係.svg)`
  - 画像の直後の行にキャプションを置く: `*壁内の区の位置関係 (ch035 巻頭図をもとに作成)*`
- 図版は `index.md` に載せない。ページの構成要素であって独立ページではない
- 図版の追加・更新は `log.md` に記録する
