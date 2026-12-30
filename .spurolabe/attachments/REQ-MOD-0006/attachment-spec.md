# 要件添付ファイル機能 設計メモ

要件に設計メモ・JSON サンプル・ワイヤーフレーム画像などを紐づけるための **軽量参照機構** です。

> ファイル本体は IR JSON や単一 HTML スナップショットへ埋め込まず、ライブダッシュボード（`spurolabe dashboard`）でのみ安全にプレビューします。

## 配置規約

- 単一要件向け: `.spurolabe/attachments/<REQ-ID>/<kebab-case-name>.<ext>`
- 複数要件で共有: `.spurolabe/attachments/shared/<kebab-case-name>.<ext>`

## `.sysml` での宣言例

```sysml
requirement <'REQ-MOD-0006'> '要件添付ファイル管理とプレビュー' {
    doc /* 要件説明本文。
    @attach REQ-MOD-0006/attachment-spec.md 添付ファイル機能 設計メモ
    @attach REQ-MOD-0006/ir-attachment-sample.json IR添付メタデータJSONサンプル
    */
}
```

## 対応形式と制限

| 種別 | 拡張子例 | ライブプレビュー | 上限 / 安全対策 |
| --- | --- | --- | --- |
| Markdown | `.md`, `.markdown` | 描画表示（原文切替可） | 100 KB / `dangerouslySetInnerHTML` 不使用 |
| JSON | `.json` | 整形表示 | 100 KB |
| テキスト | `.yaml`, `.toml`, `.txt`, `.svg` 等 | 生テキスト表示 | 100 KB / `.svg` は XSS 防止のためテキスト扱い |
| 画像 | `.png`, `.jpg`, `.jpeg`, `.webp`, `.gif` | インライン画像表示 | 10 MB / `nosniff` ヘッダー付与 |
| その他 | 上記以外 | 非対応（VS Code リンク） | メタデータのみ表示 |

## 確認チェックリスト

- [x] `attachment_paths` 外へのパストラバーサル・シンボリックリンク脱出を拒否
- [x] 欠損ファイル時に `W_ATTACHMENT_MISSING` 警告を出力
- [x] Git 変更ファイルを `ImpactView` で **添付** として自動追跡
- [ ] 将来検討: 添付ファイル追加時の自動テンプレート生成コマンド
