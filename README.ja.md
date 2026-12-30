<p align="center">
  <img src="docs/assets/spurolabe-logo.png" alt="Spurolabe" width="420" />
</p>

<p align="center">
  <a href="README.md">English</a> | 日本語
</p>

> **Know what your AI built.**
> AI コーディングエージェントにコードを書かせ続けても、開発者自身が「全体構造」「要求」「実装」「テスト証拠」を見失わず理解し続けるためのシステム可視化・トレーサビリティツール。

`spurolabe` は、AI エージェントが維持する軽量な SysML v2 モデル（ `.spurolabe/model/*.sysml` ）と、実ソースコードの `@func` / `@req` コメントタグ、および実テストランナーの JUnit XML 実行結果を突き合わせ、 **CLI ゲート検査** と **ローカル Web ダッシュボード / 単一 HTML Snapshot** として可視化します。


<p align="center">
  <img src="docs/assets/screen-overview.png" alt="Spurolabe Dashboard Overview" width="960" />
</p>


---

## 1. Spurolabe とは

### 解決したい課題
AI エージェントによる開発が進むと、次の問題が起きやすくなります。

- システム全体の構造やコンポーネント間の接続関係が把握しづらくなる。
- どの要求が実装済みで、どのテストが不足・失敗しているか分からなくなる。
- AI が過去の設計意図や制約を忘れて変更に矛盾が生じる。

### 3 つの設計原則
1. **Zero modeling effort for users** : ユーザー自身が SysML v2 を手書きする必要はありません。同梱の Agent Skill 経由で AI エージェントがモデルを維持・更新します。
2. **Evidence over AI claims** : 「AI が実装したと言うか」ではなく、実コードの `@func` / `@req` タグと JUnit XML の実測結果だけを根拠（証拠）として扱います。
3. **Simple outside, rigorous inside** : 内部モデルは `opensysml` による厳密な SysML v2 解析と構造 Linter で検証しつつ、ダッシュボードでは **Use Cases / Components / Features / Requirements / Test Cases** の 5 概念へ分かりやすく翻訳して表示します。

### ダッシュボード 6 画面
- **Summary** : プロジェクト KPI、V&V ヘルス概要、ユースケース検証サマリー、Baseline Diff サマリー、 `[INFERRED]` AI 推定レビュー待ち、設計判断（ADR）、およびコード帰属カバレッジの一覧。
- **Impact** : Git 差分（ `--git-base` ）、Baseline Diff、またはインタラクティブな What-If 選択を起点にした変更影響分析。影響するユースケース・アクター、1-hop の構成／Activity 隣接要素、影響要件、再実行対象テスト、関連 ADR を表示。
- **System Overview** : 4 つのサブビューを切り替えて全体像を把握。
  - **Use Cases** : ユースケース単位の 3 カラムフォーカス図（アクター → 対象システム境界内の主ユースケース・ `<<include>>` ユースケース → 割当済み要件・関連 Activity Flow ）と、アクタードロップダウン・検索・図へのワンクリックジャンプを備えた一覧モード。
  - **Architecture** : `@xyflow/react` ＋ `@dagrejs/dagre` によるコンポーネント構成・ポート接続・機能配置の俯瞰図（ドラッグ配置の `localStorage` 保持・配置リセット・スニペット・エディタディープリンク対応）。
  - **Activity Flow** : `decide` / `merge` / `fork` / `join` および `flow of` エッジを含む処理・データフロー図。
  - **State Machine** : コンポーネントの状態遷移とガード条件のライフサイクル図。
- **Requirements** : 折りたたみ可能な要件ツリー、4 値信号機（ `pass` / `warn` / `fail` / `unlinked` ）、3 証拠バッジ（ `Model` / `Impl` / `Test` ）、 `@attach` 添付ファイルプレビュー（Markdown / JSON / 画像）、 `@func` 実装コードと `@req` テストコードの並列見比べペイン。
- **Verification** : JUnit XML 由来のテスト実行結果一覧、要対応フィルタ、モデル診断（Diagnostics）、および孤立タグ一覧（ `orphan_code_links` ）。
- **Files** : 多言語シンボルグラフによるボトムアップコード帰属解析（ `U0`–`U3` 未モデル化コード検知）と Cobertura XML / LCOV 動的カバレッジ（ `U4_UNCOVERED_BEHAVIOR` ）エクスプローラー。


| Summary | Impact |
| - | - |
| ![Summary](docs/assets/screen-summary.png) | ![Impact](docs/assets/screen-impact.png) |

| System Overview | Requirements |
| - | - |
| ![System Overview](docs/assets/screen-overview.png) | ![Requirements](docs/assets/screen-requirements.png) |

| Verification | Files |
| - | - |
| ![Verification](docs/assets/screen-verification.png) | ![Files](docs/assets/screen-files.png) |


### その他の主な機能
- **インタラクティブな Inspector Drawer** : リサイズ可能なサイドパネルで、選択したユースケース・アクター・要素の詳細・出典・ADR・添付ファイル・スニペット・エディタリンクを確認可能。
- **単一 HTML Snapshot 出力** : サーバー不要でオフライン配布できる自己完結型 HTML レポート（ `spurolabe export --format html` ）。
- **オフライン多言語 UI ＆ テーマ切替** : EN / 日本語切替およびライト / ダークモード切替。
- **4 環境対応エディタディープリンク** : **VS Code** / **Cursor** / **Antigravity** / **Windsurf** / **VS Code Insiders** / **Zed** の 6 エディタと `Auto` / `Local` / `WSL2` 接続モードに対応（ライブ起動時は `WSL_DISTRO_NAME` を自動検出）。
- **ADR・添付ファイル・多言語モデル** : 設計判断記録（ `decision_paths` ）、要件添付ファイル（ `@attach` / `attachment_paths` ）、サイドカー翻訳 YAML（ `model_locales` / `spurolabe locale sync` ）に対応。
- **意味的 Baseline Diff** : `--baseline` によりスプリントやコミット間の差分と葉要件の退行を自動検知。

---

## 2. インストール ＆ 動作要件

### 最短インストール

```bash
# pip でインストール
pip install spurolabe

# または uv / pipx で CLI ツールとして分離インストール
uv tool install spurolabe
pipx install spurolabe
```

動作確認：

```bash
spurolabe --version
spurolabe --help
```

ソースからの wheel（ `.whl` ）ビルドや開発用セットアップについては [7. 開発・コントリビュート・セキュリティ・ライセンス](#7-開発コントリビュートセキュリティライセンス) を参照してください。

### 動作要件
- **Python 3.11 以上**
- **初回実行時ネットワーク（またはオフラインバイナリ指定）** : 初回解析時のみ `opensysml` SDK が `sysml-grpc` バイナリ（約 59 MB）を `~/.opensysml/bin/sysml-grpc` へ自動ダウンロードします（ 2 回目以降はオフラインで高速起動。完全オフライン環境では環境変数 `OPENSYSML_BINARY=/path/to/sysml-grpc` で代替可能）。

### 対応開発言語
解析・トレーサビリティ対応範囲は言語ごとに次の 3 段階に分かれます（テスト実行結果の取り込みは、言語を問わず **JUnit XML** を出力できるテストランナーとの併用が前提です）。

| 対応レベル | 対象言語 | できること・備考 |
| --- | --- | --- |
| **フル対応** | **Python** （ `.py`, `.pyi` ）<br>**TypeScript / JavaScript** （ `.ts`, `.tsx`, `.js`, `.jsx`, `.mjs`, `.cjs` ）<br>**Rust** （ `.rs` ）<br>**C++** （ `.cpp`, `.cc`, `.cxx`, `.hpp`, `.hh`, `.hxx`, `.h` ） | `@func` / `@req` タグ抽出、関数・クラス・構造体・テスト名抽出、ブロック単位のスニペット切り出し（最大 40 行）、 `tree-sitter` による **多言語シンボルグラフ・ボトムアップ帰属解析（ `U0`–`U3` 未モデル化コード検知）** 、Cobertura XML / LCOV による **動的カバレッジ連携（ `U4_UNCOVERED_BEHAVIOR` 検知）** 、 `spurolabe discover` の構成・テスト検出、および JUnit XML 突合（ `pytest` / `Vitest` / `Jest` / `cargo nextest` / GoogleTest 等）に対応しています。 |
| **`discover` 構成・言語認識** | **Go** （ `.go` ） / **Java** （ `.java` ） / **Kotlin** （ `.kt` ） / **C#** （ `.cs` ） / **Ruby** （ `.rb` ） | `spurolabe discover` や `spurolabe init` のレイアウト自動検出・言語集計（ Go は `func` 、Java / Kotlin / C# は型名抽出も可）に対応しています。 `CodeScanner` 専用の構文抽出は未実装のため、下記フォールバック扱いとなります。 |
| **汎用コメントフォールバック** | `#` / `//` / `/*` / `*` コメントを書けるその他テキスト言語 | 設定ファイルの除外対象外であれば `@func` / `@req` タグ自体は認識します。ただし、シンボル名が取得できないため **JUnit XML とのテスト突合は行えず** （テストは `not_executed` 扱い）、スニペットも前後固定行（上 2 行〜下 10 行）での切り出しになります。 |

---

## 3. クイックスタート

### A. 自分のプロジェクトへ導入する（新規・既存プロジェクト共通）

1. 対象プロジェクトのルートで初期化を実行します（既定では `.agents/skills/` 配下に 2 つの Agent Skill を配置し、既存の `src` / `tests` レイアウトも自動検出して `.spurolabe/config.toml` へ反映します）。

```bash
cd /path/to/your-project
spurolabe init
```

2. モデル（ `.spurolabe/model/system.sysml` ）とコード・テストを揃えます。
   - **既存プロジェクトへ途中導入する場合** : まず `spurolabe discover --format summary` で構成を確認するか、AI エージェント上で `spurolabe-import` スキル（ Claude Code / Cursor は `/spurolabe-import` 、Codex CLI は `$spurolabe-import` 、Antigravity 等は自然言語で「spurolabe で取り込んで」）を起動し、4 段階ブートストラップ（探索 → Read-Only モデル案確認 → `@func` / `@req` 付与 → ベースライン確定）を進めます。
   - AI がコードから推定した要素には `doc /* [INFERRED: <出典パス>] ... */` を付与し、人間が確認してマーカーを外すまでダッシュボードの「AI 推定」バッジ・フィルタおよび `spurolabe check` 注記で要レビュー対象として可視化されます。
   - **新規開発・日常運用する場合** : 同梱の `spurolabe` スキルを使って、機能追加ごとに `.sysml` と `@func` / `@req` タグを同期します。
3. 各言語のテストランナーで `.spurolabe/reports/junit/` 配下へ JUnit XML を出力します。

```bash
# Python の例
pytest --junitxml=.spurolabe/reports/junit/pytest.xml

# TypeScript / Vitest の例
vitest run --reporter=junit --outputFile=.spurolabe/reports/junit/vitest.xml
```

4. 整合性を確認し、ダッシュボードを起動します。

```bash
spurolabe check
spurolabe dashboard
```

### B. 同梱のサンプル（ TaskApp Showcase ）を今すぐ試す

リポジトリには Python（ `pytest` ）＋ TypeScript（ `Vitest` ）混在のショーケースサンプル [examples/task_app](examples/task_app) が同梱されています（ **Use Cases / Activity Flow / State / ADR / `@attach` / `[INFERRED]` / Impact / `--baseline` Diff** をすべて収録。各画面の見どころは [examples/README.md](examples/README.md) を参照してください）。

```bash
# 1. CI ゲートチェック（既定は exit 0。未検証要件 1 件を --strict で厳格検証すると exit 1）
spurolabe check --workspace examples/task_app
spurolabe check --strict --workspace examples/task_app

# 2. 同梱ベースラインとの意味的 Diff チェック
spurolabe check --baseline examples/task_app/baseline.json --workspace examples/task_app

# 3. ローカル Web ダッシュボードを起動（ http://127.0.0.1:8765 ）
spurolabe dashboard --baseline examples/task_app/baseline.json --workspace examples/task_app

# 4. サーバー不要の単一 HTML Snapshot を出力してブラウザで開く
spurolabe export --format html --output /tmp/taskapp-dashboard.html --baseline examples/task_app/baseline.json --workspace examples/task_app
```

---

## 4. 基本ワークフロー

### 4.1 同梱 Agent Skill による AI 運用
`spurolabe init` は対象ツールに応じて 2 つの Agent Skill（日常運用用の `spurolabe` と、既存プロジェクト取り込み用の `spurolabe-import` ）を自動配置します。

- `--target agents` （既定）: `.agents/skills/`
- `--target claude` : `.claude/skills/`
- `--target codex` : `.codex/skills/`
- `--target cursor` : `.cursor/skills/`
- `--target none` : `.spurolabe/` のみ作成し、Skill 配置をスキップ

Spurolabe 本体をアップデートした後は、導入先プロジェクトで `spurolabe sync` を実行すると、ユーザーモデル・ADR・ `config.toml` を壊さずに Agent Skill や管理ファイル（ `.spurolabe/reports/.gitignore` ）を最新化できます。

### 4.2 ソース・テストへのタグ付け規約（ `@func` / `@req` ）
正規表現 `@(func|req)\s+((?:FUNC|REQ)-[A-Z][A-Z0-9]{1,7}-\d{4,})\b` に一致するコメントを、対象シンボル（関数・クラス・構造体・ `it()` / `test()` ）の直前に記載します。

- **役割分離** : 実装側（ `src_paths` ）には **`@func`** のみ、テスト側（ `test_paths` ）には葉要件を対象とした **`@req`** のみを記載してください。
- **複数 ID 指定** : カンマ区切りではなく、キーワードを反復します（例： `@req REQ-API-0001` と `@req REQ-API-0002` を別行に記載）。

```python
# src/task_api.py
# @func FUNC-API-0001
def create_task(title: str) -> dict: ...


# tests/test_task_api.py
# @req REQ-API-0001
# @req REQ-API-0002
def test_create_task() -> None: ...
```

```ts
// src/web_client.tsx
// @func FUNC-UI-0001
export function renderTaskList() { ... }

// tests/web_client.test.tsx
// @req REQ-UI-0001
it("renders created tasks", () => { ... });
```

```rust
// src/worker.rs
// @func FUNC-API-0001
pub fn process_job() { ... }

// tests/worker_test.rs
// @req REQ-API-0001
#[test]
fn worker_executes_job() { ... }
```

### 4.3 `--baseline` を使った意味的 Diff ＆ 退行遮断
機能改修の前に現在の IR JSON を保存しておくと、変更後に要件の増減・V&V 状態の退行／改善・アーキテクチャ接続／状態遷移の差分を自動検出できます。

```bash
# 変更前のベースラインを保存
spurolabe export --format json --output .spurolabe/reports/baseline.json

# モデル・実装・テスト変更後に差分チェック（葉要件の V&V 退行があれば既定で exit 1 で遮断）
spurolabe check --baseline .spurolabe/reports/baseline.json

# 意図的な退行を許容して通過させる場合のみ --allow-regression を指定
spurolabe check --baseline .spurolabe/reports/baseline.json --allow-regression

# Diff 情報を含めた JSON / HTML を出力（退行があっても出力は成功）
spurolabe export --format json --output current_ir.json --baseline .spurolabe/reports/baseline.json
```

補足：
- `--baseline` なしの `spurolabe check` 単体実行には退行ゲートは影響しません。
- 親要件のロールアップ変化のみ（例：計画中の `unlinked` 子要件を追加した場合）は遮断せず、 **葉要件（ `is_leaf: true` ）の退行のみ** を遮断します。
- 行番号ズレによる誤検知を避けるため、 `location` の移動は無視し、接続・遷移も連番ではなく端点・トリガーの意味的キーで比較します。

### 4.4 変更影響分析（ `spurolabe impact` ）
現在の変更（作業ツリー差分・ `--git-base` コミット差分・ `--baseline` モデル差分）または What-If 起点（ `--target` / `--file` ）から、直接影響・1-hop 間接影響（構成接続および Activity Flow ）・関連 ADR・再実行対象テスト・未紐付け変更ファイルを軽量に出力します。

```bash
# 現在の変更（＋ main からの差分・ベースラインモデル差分）の影響範囲を確認
spurolabe impact --git-base main --baseline .spurolabe/reports/baseline.json

# 編集前の What-If シミュレーション（出力済み IR を再利用すると OpenSysML 起動を省略）
spurolabe impact --target FUNC-MOD-0004 --ir .spurolabe/reports/baseline.json
spurolabe impact --file src/spurolabe/service.py --format json

# 再実行対象のテストファイルのみ出力してテストランナーへ渡す
spurolabe impact --tests-only
```

### 4.5 設計判断（ADR）・添付ファイル（ `@attach` ）・多言語モデル
- **設計判断 ADR（ `decision_paths` ）** : `.spurolabe/docs/decisions/` （既定）配下の YAML フロントマター付き Markdown により、設計判断（ `accepted` / `superseded` 等）を要件・コンポーネント・影響分析と関連付けます。
- **要件添付ファイル（ `@attach` / `attachment_paths` ）** : 要件の `doc /* ... */` 内に `@attach <相対パス>` を記述すると、 `.spurolabe/attachments/` 配下の仕様書・JSON サンプル・ワイヤーフレーム等をライブダッシュボードの Inspector Drawer で安全にプレビューできます。
- **多言語サイドカー翻訳（ `model_locales` / `locale_paths` ）** : `.spurolabe/model/*.sysml` を基準言語（例： `en` ）に統一し、 `spurolabe locale sync` で `.spurolabe/locales/ja.yaml` などの翻訳 YAML を管理できます。翻訳診断（ `L1`–`L3` `info` / `L4` `warning` ）は CI ゲートを落としません。

### 4.6 4 値信号機・警告（ `W1`–`W5` ）・開世界 Linter（ `M1`–`M4` ）
葉要件（ `is_leaf: true` ）は以下の 4 ステータスで評価され、CI ゲートに反映されます。

| ステータス | 意味 | CI ゲート（既定） |
| --- | --- | --- |
| **`pass`** | 制約検証・コードリンク・JUnit 実行結果がすべて揃って成功 | 通過（ `exit 0` ） |
| **`warn`** | テスト成功だが `@func` 未付与（ `W1` ）、モデル割当漏れ（ `W2` ）、一部 skip（ `W3` ）、非葉タグ（ `W4` ）、子警告伝播（ `W5` ） | 通過（ `exit 0` ） |
| **`unlinked`** | 紐づく `@req` テストがない、または未実行 | 既定は許可（ `exit 0` 、 `--strict` 指定時は遮断 `exit 1` ） |
| **`fail`** | SysML 制約違反または JUnit テスト失敗・エラー | 遮断（ `exit 1` ） |

将来の SysML v2 拡張構文（ `analysis def`, `allocation def` 等）を阻害しない **開世界オントロジー Linter** が構造違反を検査します。

- `M1_ID_ON_DEFINITION` （ **`error` / 遮断** ）: `part def` / `requirement def` 等の型定義に `<'REQ-...'>` / `<'FUNC-...'>` / `<'UC-...'>` を付与している
- `M2_REQ_DEPTH_EXCEEDED` （ `warning` ）: 要件ツリーのネスト深さが 6 階層以上に達している
- `M3_MISSING_DOC` （ `warning` ）: Component / Feature / Requirement / Use Case に `doc /* ... */` が欠落している
- `M4_UNOWNED_FEATURE` （ `warning` ）: `perform action` / `action` の `FUNC` がどの Component にも所属していない

---

## 5. コマンド一覧（ CLI リファレンス ）

すべてのサブコマンドは共通オプション `--workspace <path>` （省略時はカレントディレクトリ）を受け付けます。

### グローバルオプション

| オプション | 説明 |
| --- | --- |
| `--version, -V` | インストール済み `spurolabe` のバージョン（例： `spurolabe 0.1.0` ）を表示して終了 |

### `spurolabe init`
プロジェクトに `.spurolabe/` 設定一式と 2 つの Agent Skill（ `spurolabe` / `spurolabe-import` ）を初期生成します。既存のソース・テストディレクトリがあれば自動検出し、既存ファイルは `--force` 無しでは上書きしません。

| オプション | 既定値 | 説明 |
| --- | --- | --- |
| `--target <agents\|claude\|codex\|cursor\|none>` | `agents` | 同梱 Agent Skill の配置先ディレクトリ（ `none` で配置スキップ） |
| `--lang <code>` | `en` | SysML v2 モデルの要素名・ `doc /* ... */` ・コメントに使う基準自然言語（ `ja` 指定時は日本語スターターモデルを生成） |
| `--locales <codes>` | なし | 多言語モデリング用のサイドカー翻訳ロケール（複数回・カンマ区切り指定可。例： `--locales ja,es` ） |
| `--force` | `false` | 既存のスターターファイルを強制上書き |
| `--workspace <path>` | カレントディレクトリ | 導入先プロジェクトのルートパス |

### `spurolabe sync`
Spurolabe 本体をアップデートした後に、 **ユーザー資産（ `.spurolabe/model/*.sysml` ・ADR・ `.spurolabe/config.toml` ）を上書きせず** 、導入済み Agent Skill と `.spurolabe/reports/.gitignore` などの管理資産だけを最新テンプレートへ同期します。未設定の新規推奨 `config.toml` キーがあればスニペットを通知します。

| オプション | 既定値 | 説明 |
| --- | --- | --- |
| `--target <agents\|claude\|codex\|cursor\|none>` | 自動検出 | 同期対象の Agent Skill 配置先（複数回指定可） |
| `--dry-run` | `false` | ファイルを書き換えずに更新予定と新規 `config.toml` キーだけを表示 |
| `--workspace <path>` | カレントディレクトリ | 対象プロジェクトのルートパス |

### `spurolabe locale sync`
多言語モデリング用のサイドカー翻訳 YAML（ `.spurolabe/locales/<lang>.yaml` ）を生成・更新します。既存翻訳を保持しつつ、原文変更があった項目には `# STALE` コメントを付与します。

| オプション | 既定値 | 説明 |
| --- | --- | --- |
| `--lang <codes>` | `model_locales` | 同期対象のロケールコード（複数回・カンマ区切り指定可） |
| `--dry-run` | `false` | ファイルを書き換えずに生成・更新予定だけを表示 |
| `--prune` | `false` | 現在のモデルに存在しない孤立（ Orphan ）翻訳キーを削除 |
| `--workspace <path>` | カレントディレクトリ | 対象プロジェクトのルートパス |

### `spurolabe discover`
`OpenSysML` を起動せずにディレクトリ構成、言語内訳、推定テストランナー、仕様書候補、シンボル・テスト一覧、既存の `.sysml` / `@func` / `@req` タグを高速に走査して出力します。

| オプション | 既定値 | 説明 |
| --- | --- | --- |
| `--scope <path>` | なし | 探索対象を指定ディレクトリ／ファイルに限定（複数回指定可） |
| `--format, -f <json\|summary>` | `json` | 出力形式（ `json` : 構造化インベントリ / `summary` : 人間向け要約） |
| `--output, -o <path>` | 標準出力 | 結果をファイルへ書き出す場合の出力先パス |
| `--max-files <int>` | `200` | 詳細出力するソース／テストファイル数の上限 |
| `--workspace <path>` | カレントディレクトリ | 対象プロジェクトのルートパス |

### `spurolabe check`
モデル解析・コードスキャン・JUnit XML / 任意カバレッジ突合を実行し、V&V サマリー・診断詳細・（指定時は）Diff サマリーを出力して CI ゲートコード（ `0` または `1` ）で終了します。

| オプション | 既定値 | 説明 |
| --- | --- | --- |
| `--junit <path-or-glob>` | 設定値 | 読み込む JUnit XML パスまたは glob（複数回指定可） |
| `--coverage <path-or-glob>` | 設定値 | 読み込む Cobertura XML / LCOV パスまたは glob（複数回指定可） |
| `--baseline <prev_ir.json>` | なし | 意味的 Diff を計算するベースライン IR JSON（葉要件の V&V 退行があれば既定で `exit 1` ） |
| `--allow-regression` | `false` | `--baseline` 比較時の葉要件 V&V 退行・新規未モデル化／未実行挙動を許容する |
| `--unmodeled-mode <off\|file\|reachability>` | 設定値 | ボトムアップ帰属解析モードを上書き |
| `--unmodeled-scope <all\|changed>` | 設定値 | ボトムアップ帰属解析の対象範囲を上書き |
| `--fail-on-unmodeled` | `false` | 未モデル化コード（ `U1`–`U3` ）が存在する場合に `exit 1` |
| `--fail-on-uncovered` | `false` | 未実行の帰属済み挙動（ `U4_UNCOVERED_BEHAVIOR` ）が存在する場合に `exit 1` |
| `--git-base <ref>` | なし | 作業ツリー差分に加えて `<ref>...HEAD` の変更ファイルも収集 |
| `--strict` | `false` | `unlinked` な葉要件が 1 件でも存在する場合に `exit 1` |
| `--src <path>` | 設定値 | `@func` スキャン対象ディレクトリを上書き（複数回指定可） |
| `--tests <path>` | 設定値 | `@req` スキャン対象ディレクトリを上書き（複数回指定可） |
| `--workspace <path>` | カレントディレクトリ | 対象プロジェクトのルートパス |

**終了コード `1` になる条件** : モデル構文エラー / `M1_ID_ON_DEFINITION` / `structural_errors > 0` / `orphan_code_links > 0` / `fail` 要件が存在 / （ `--baseline` 指定かつ `--allow-regression` 未指定時に）葉要件の V&V 退行が存在 / （ `--strict` または `strict = true` 有効時に） `unlinked` 要件が存在 / 未モデル化・未実行フラグ有効時の該当検出 / 設定・ベースライン読込エラー。

### `spurolabe export`
共通 IR v0.2.0 JSON または自己完結型の単一 HTML Snapshot をファイルへ書き出します。

| オプション | 必須 | 説明 |
| --- | --- | --- |
| `--format, -f <html\|json>` | **必須** | 出力形式（ `html` : 単一 HTML Snapshot / `json` : 共通 IR JSON） |
| `--output, -o <path>` | **必須** | 出力先ファイルパス（相対パスは `--workspace` 基準で解決） |
| `--junit <path-or-glob>` | 任意 | JUnit XML パスまたは glob（複数回指定可） |
| `--coverage <path-or-glob>` | 任意 | Cobertura XML / LCOV パスまたは glob（複数回指定可） |
| `--baseline <prev_ir.json>` | 任意 | 出力 IR の `diff` フィールドに埋め込むベースライン JSON |
| `--git-base <ref>` | 任意 | `<ref>...HEAD` の変更ファイルも `provenance` に収集 |
| `--link-root <path-or-uri>` | 任意 | エディタリンク基点（ `workspace_root` ）の上書き（ローカルパスまたは `vscode://vscode-remote/wsl+Ubuntu/home/me/repo` 等の URI プレフィックス） |
| `--workspace <path>` | 任意 | 対象プロジェクトのルートパス |

### `spurolabe impact`
現在の変更状況または What-If シミュレーション起点から、軽量な読み取り専用の影響分析結果（ `impact-0.1` ）を出力します。

| オプション | 既定値 | 説明 |
| --- | --- | --- |
| `--target, -t <id\|name>` | なし | What-If 起点要素（ `REQ-*` / `FUNC-*` / `UC-*` / Component の ID・名前。 `requirement:` / `feature:` / `use_case:` / `component:` 接頭辞対応、複数回指定可） |
| `--file <path>` | なし | What-If 起点の仮想変更ファイルパス（複数回指定可、 `--target` と併用可） |
| `--git-base <ref>` | なし | Git モード専用。 `<ref>...HEAD` のコミット済み差分も影響起点に含める |
| `--baseline <prev_ir.json>` | なし | Git モード専用。前回 IR との意味的 Diff で検出した追加・変更要素も影響起点に含める |
| `--ir <ir.json>` | なし | 出力済み共通 IR JSON を読み込み、OpenSysML 再解析を省略して高速実行 |
| `--format, -f <summary\|json>` | `summary` | 出力形式（ `summary` / `json` ） |
| `--tests-only` | `false` | 影響を受けるテストファイルパスのみを 1 行ずつ出力（ `--format json` とは併用不可） |
| `--output, -o <path>` | 標準出力 | 結果をファイルへ書き出す場合の出力先パス |
| `--junit <path-or-glob>` | 設定値 | 読み込む JUnit XML パスまたは glob（ `--ir` 未使用時、複数回指定可） |
| `--src <path>` | 設定値 | `@func` スキャン対象ディレクトリを上書き（ `--ir` 未使用時、複数回指定可） |
| `--tests <path>` | 設定値 | `@req` スキャン対象ディレクトリを上書き（ `--ir` 未使用時、複数回指定可） |
| `--workspace <path>` | カレントディレクトリ | 対象プロジェクトのルートパス |

### `spurolabe dashboard`
ローカルループバックアドレス（既定： `127.0.0.1:8765` ）限定で FastAPI ＋ React Web ダッシュボードを起動します。画面右上の Refresh ボタンでモデル・コード・JUnit XML を再解析できます。

| オプション | 既定値 | 説明 |
| --- | --- | --- |
| `--port <int>` | 設定値（ `8765` ） | ローカルサーバーの待ち受けポートを上書き |
| `--no-open` | `false` | 起動時のブラウザ自動起動を抑止 |
| `--junit <path-or-glob>` | 設定値 | JUnit XML パスまたは glob（複数回指定可） |
| `--coverage <path-or-glob>` | 設定値 | Cobertura XML / LCOV パスまたは glob（複数回指定可） |
| `--baseline <prev_ir.json>` | なし | Summary 差分表示に使うベースライン JSON |
| `--git-base <ref>` | なし | Impact ビュー向けに `<ref>...HEAD` の変更ファイルも収集 |
| `--link-root <path-or-uri>` | 設定値 | エディタリンク基点の上書き（ローカルパスまたは明示 URI プレフィックス） |
| `--workspace <path>` | カレントディレクトリ | 対象プロジェクトのルートパス |

---

## 6. 設定ファイル ＆ ディレクトリ構成

`spurolabe init` で生成される構成（任意の ADR・添付ファイル・ロケールディレクトリも併記）：

```text
<target-project>/
├── .spurolabe/
│   ├── config.toml          # プロジェクト固有設定
│   ├── model/
│   │   └── system.sysml     # SysML v2 モデル（複数 .sysml 分割可）
│   ├── docs/decisions/      # 任意: ADR Markdown（decision_paths）
│   ├── attachments/         # 任意: @attach 添付ファイル（attachment_paths）
│   ├── locales/             # 任意: サイドカー翻訳 YAML（locale_paths）
│   └── reports/             # JUnit XML / カバレッジ / HTML 出力先（自動生成 .gitignore）
│       ├── .gitignore
│       ├── .gitkeep
│       ├── junit/
│       │   ├── pytest.xml
│       │   └── vitest.xml
│       └── coverage/        # 任意: Cobertura XML / LCOV レポート
└── .agents/skills/
    ├── spurolabe/
    │   ├── SKILL.md
    │   └── references/
    │       ├── modeling-rules.md
    │       └── troubleshooting.md
    └── spurolabe-import/
        ├── SKILL.md
        └── references/
            ├── modeling-rules.md
            └── troubleshooting.md
```

自動生成される `.spurolabe/reports/.gitignore` はホワイトリスト方式で、JUnit XML・HTML Snapshot・一時 JSON・ **`baseline.json`** を既定で除外します。チームで `baseline.json` を Git 追跡したい場合のみ、同ファイル内の `# !baseline.json` のコメントを外してください（個人パス混入を避けるため `config.toml` の `link_root` 設定も推奨します）。

### `.spurolabe/config.toml` の全項目

```toml
# opensysml SDK で読み込むモデルファイルまたはディレクトリ
model_paths = [".spurolabe/model"]

# 任意: ADR Markdown・@attach 添付ファイル・サイドカー翻訳 YAML のディレクトリ
decision_paths = [".spurolabe/docs/decisions"]
attachment_paths = [".spurolabe/attachments"]
locale_paths = [".spurolabe/locales"]

# SysML v2 モデルの要素名・doc コメント・注釈の基準記述言語（例: "en", "ja"）
model_language = "en"

# 任意: 多言語サイドカー翻訳ロケール（既定は空配列＝単一言語モード）
model_locales = []

# IR / HTML スナップショットへ埋め込むコードスニペットの最大行数（既定: 40）
max_snippet_lines = 40

# CodeScanner が探索するソース / テストディレクトリ
src_paths = ["src"]
test_paths = [
  "tests",
  "**/__tests__/**",
  "**/test/**",
  "**/*.test.*",
  "**/*.spec.*",
  "**/*_test.*",
]

# スキャンから除外するディレクトリ名または相対パス
exclude = [
  ".git",
  ".venv",
  "node_modules",
  "dist",
  "build",
  "target",
  ".spurolabe/reports",
]

# 読み込む JUnit XML ファイルパスまたは glob パターン
junit_xml = [".spurolabe/reports/junit/*.xml"]

# CI ゲートとエディタリンクの既定値（true にすると未検証要件も exit 1 で遮断）
strict = false
link_root = ""

# ローカルダッシュボード設定（セキュリティ上、127.0.0.1 / localhost / ::1 のみ許可）
[dashboard]
host = "127.0.0.1"
port = 8765

# ボトムアップ多言語コード帰属・動的カバレッジ連携設定
[code_attribution]
mode = "reachability" # "off" | "file" | "reachability"
scope = "all"         # "all" | "changed"
enforcement = "warn"  # "warn" | "fail" | "fail_on_new"
ignore = [
  "**/__init__.py",
  "**/*.d.ts",
  "**/types/**",
]
coverage_reports = [
  ".spurolabe/reports/coverage/*.xml",
  ".spurolabe/reports/coverage/*.info",
  ".spurolabe/reports/coverage/*.lcov",
]
coverage_enforcement = "warn" # "warn" | "fail" | "fail_on_new"
```

---

## 7. 開発・コントリビュート・セキュリティ・ライセンス

### プロジェクトのステータスと AI 支援開発について
Spurolabe は、AI コーディングエージェントを積極的に活用して開発し、 **Spurolabe 自身でドッグフーディング（ `.spurolabe/` ）しながら管理しているパブリックアルファ版** の OSS です。
全体構成・要求・中粒度の機能分解・テストとの紐付けは Spurolabe 自身と自動テスト／型検査／Lint によって継続検証していますが、生成された実装コードの全行を人間が手動監査しているわけではありません。

- **ネットワーク境界** : 同梱 Web ダッシュボードはローカルループバック（ `127.0.0.1` / `localhost` / `::1` ）専用であり、外部ネットワークへの公開は想定していません。
- **コントリビュート** : 最小再現手順や回帰テストケースを添えたバグ報告・PR は特に助かります（ [CONTRIBUTING.md](CONTRIBUTING.md) 参照）。

### ソースからのセットアップ・wheel ビルド
**Python 3.11 以上** および **Node.js / npm** （Git 管理外の React ダッシュボード静的配信アセットと HTML Snapshot テンプレートをビルドするため）が必要です。

```bash
# 1. リポジトリを取得して仮想環境を作成・開発依存を導入
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# 2. React ダッシュボード（静的配信用 + 単一 HTML Snapshot テンプレート）をビルド
npm --prefix frontend install
npm --prefix frontend run build:all
```

テスト・検証・wheel ビルド手順：

```bash
# Python 単体・結合テスト
.venv/bin/pytest -v

# React ダッシュボードのテスト・Lint・両モードビルド・ライセンス一覧同期
npm --prefix frontend run test
npm --prefix frontend run lint
npm --prefix frontend run build:all
npm --prefix frontend run licenses:sync

# ランタイム依存ライセンスおよび同梱表記の整合性チェック
.venv/bin/python scripts/check_licenses.py

# 配布用 wheel のビルド（必ず build:all の後に実行）
.venv/bin/python -m pip wheel --no-deps . -w dist
unzip -l dist/spurolabe-*.whl
```

ローカルビルドした `.whl` を別プロジェクトへ導入する場合：

```bash
pip install /path/to/spurolabe/dist/spurolabe-*.whl
# 同じバージョンのまま再ビルドした .whl を上書き反映する場合
pip install --force-reinstall --no-deps /path/to/spurolabe/dist/spurolabe-*.whl
```

### コントリビュート・セキュリティ・変更履歴
- **コントリビュートガイド**: [CONTRIBUTING.md](CONTRIBUTING.md)
- **セキュリティポリシー**: 脆弱性は [SECURITY.md](SECURITY.md) に従って非公開で報告してください
- **変更履歴**: [CHANGELOG.md](CHANGELOG.md)

### ライセンス
本プロジェクトは **Apache License 2.0** （ [LICENSE](LICENSE) / [pyproject.toml](pyproject.toml) 参照）で提供されています。

- 帰属表示: [NOTICE.md](NOTICE.md)
- フロントエンドバンドルに含まれるサードパーティ製ライブラリの著作権表示・ライセンス全文: [THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt) （単一ファイル HTML スナップショットにも `THIRD-PARTY LICENSES` コメントとして自動埋め込み）
