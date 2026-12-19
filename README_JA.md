# FiiO DAP & Snowsky Echo タグ・アートワーク互換性チェッカー（無料・読み取り専用 CLI & Windows `.exe`）

[English README is here](README.md)

> **[Python不要 Windows `.exe` をダウンロード（Release v1.1.0）](https://github.com/chaoslabwork/fiio-dap-tag-auditor/releases/latest)**  
> *100% 読み取り専用の GUI チェッカー（`fiio_dap_checker.exe`）です。初回起動時に SmartScreen が出た場合は「詳細情報」→「実行」で起動できます（[使い方・SmartScreen対処](#python-不要で使うwindows-単体チェックアプリ-fiio_dap_checkerexe) / リリースページに SHA-256 記載）。*

PC（iTunes / MusicBee / foobar2000 / Mp3tag）では完璧に表示されるのに、**FiiO 製 Android DAP（FiiO Music）や Snowsky Echo（Echo Mini）へ移した瞬間に「ジャンルが Unknown になる」「ジャケ写が出ない」** 原因を、手元の音楽フォルダで安全にチェックできる **100% 読み取り専用** の診断スクリプトです。

ファイルを一切書き換えないため、まずはご自身のライブラリに何曲の非互換トラックがあるかを確認する用途で安心してご利用いただけます。

---

## 検出できる 4 つの構造トラップ

1. **M4A (ALAC/AAC):** `gnre` Atom と `©gen` Atom の競合・不一致、干渉自由フォーム Atom (`----:`)、末尾 `\x00`（NULバイト）混入
2. **MP3:** ID3v2.3 以外（v2.2 / v2.4）、非 UTF-16 `TCON`、Latin-1 に紛れた Shift-JIS 文字化け、末尾 `APETAGEX` (APEv2)
3. **FLAC:** Vorbis Comment の小文字 `genre=` キー（大文字 `GENRE=` のみ認識する実機向け）、先頭の不正 `ID3` ヘッダ
4. **アートワーク:** Progressive JPEG (`SOF2` / `0xC2`)、非 JPEG（PNG/WebP等）、長辺 `800px` 超、`300KB` 超、`PictureType != 3`

---

## Python 不要で使う（Windows 単体チェックアプリ `fiio_dap_checker.exe`）

Python のインストールやコマンド操作なしで診断したい方は、[GitHub Releases（最新版）](https://github.com/chaoslabwork/fiio-dap-tag-auditor/releases/latest) から **`fiio_dap_checker.exe`** をダウンロードしてダブルクリックするだけで使えます（100% 読み取り専用・修復機能なし）。

1. [Releases ページ](https://github.com/chaoslabwork/fiio-dap-tag-auditor/releases/latest) から `fiio_dap_checker.exe` をダウンロードしてダブルクリックします。
2. 初回のみ **「Windows によって PC が保護されました」（SmartScreen）** と表示された場合は、画面内の **「詳細情報」→「実行」** をクリックしてください（個人開発の未署名アプリのため表示されますが、全ソースコードはこのリポジトリに公開されています）。
3. 音楽フォルダをドラッグ＆ドロップ（または「参照...」）して「診断を開始する」を押すと、ブラウザで詳細な診断レポートが開きます。

---

## 使い方（読み取り専用 CLI / Python 環境がある場合）

```bash
git clone https://github.com/chaoslabwork/fiio-dap-tag-auditor.git
cd fiio-dap-tag-auditor
pip install -r requirements.txt

# 音楽フォルダをスキャン（一切書き換えません）
python audit_dap_library.py "D:\Music"

# 必要に応じて JSON / CSV レポートを出力
python audit_dap_library.py "D:\Music" --json audit_summary.json --csv audit_report.csv
```

---

## ワンクリック修復・プレイリスト出力・Windows GUI `.exe` 完全版

診断の結果、要修復トラックが多数見つかった場合は、Python 不要でドラッグ＆ドロップするだけで修復できる **Windows GUI 単体アプリ（`fiio_dap_tool.exe`）＋ 全 Python ソースコード一式** を公開しています。

![FiiO DAP & Snowsky Echo ツールパック GUI 画面](images/fiio_dap_gui_preview_ja.png)

* **[note 有料版（国内向け・GUI .exe + 全ソース + 実機FAQ Q1〜Q9）](https://note.com/deep_crab3362/n/n52bab66f3194)**
* **[BOOTH ダウンロード版（国内向け ¥980・GUI .exe + 全ソース ZIP 単体）](https://chaoslabwork.booth.pm/items/9421832)**（※note 有料版を購入された方は記事内から同じ ZIP をダウンロードできるため、二重購入にご注意ください）
* **[Gumroad（英語圏向け $9・GUI .exe + 全ソース）](https://chaoslab3.gumroad.com/l/wawqzzf)**
* **[Zenn 無料技術解説記事](https://zenn.dev/chaoslabwork/articles/fiio-r7-android-dap-tag-artwork-adb-sync)**


---

## 個別の自動化ツール作成・Windows `.exe` 化のご相談

本ツールの個別カスタマイズや、「手元の Python スクリプトを非破壊（Dry-Run・バックアップ付き）の Windows GUI `.exe` にしたい」といったスポット相談も受け付けています。

- **対応範囲:** ローカル完結の Python 修正・安全化 / Dry-Run 付きファイル・CSV 一括処理 / 単体 GUI `.exe` 化（買い切り・ダミーデータ開発前提・目安 ¥15,000〜）
- **[自動化ツール作成・スクリプト修正のご相談フォーム](https://forms.gle/yQUyNP86AiFNvx8HA)**（返信目安：24〜48時間以内）
