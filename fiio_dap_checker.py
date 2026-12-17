#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Read-only Windows GUI Checker for FiiO DAP & Snowsky Echo (PyWebView).

Strictly read-only compatibility scanner based on `audit_dap_library.py`.
Contains zero file-modification or repair logic.
"""

from __future__ import annotations

import ctypes
import html
import os
import sys
import tempfile
import threading
import webbrowser
from pathlib import Path
from typing import Any, Dict, List, Optional

import webview
from webview.dom import DOMEventHandler

import audit_dap_library as auditor

NOTE_URL = "https://note.com/deep_crab3362/n/n52bab66f3194"

ISSUE_LABELS = {
    "m4a_gnre_atom": "M4A: 競合する gnre Atom 残存 / Conflicting gnre atom",
    "m4a_gnre_mismatch": "M4A: gnre と ©gen の不一致 / gnre vs ©gen mismatch",
    "m4a_cgen_anomaly": "M4A: ©gen 構造異常 / ©gen structure anomaly",
    "m4a_custom_genre_atom": "M4A: 干渉フリーフォーム Atom (----:) / Interfering freeform atom",
    "m4a_text_nul": "M4A: タグ末尾の NUL バイト混入 / Trailing NUL bytes",
    "mp3_not_id3v23": "MP3: ID3v2.3 以外 (v2.2/v2.4等) / Non-ID3v2.3 tag",
    "mp3_tcon_non_utf16": "MP3: ジャンル(TCON)が非 UTF-16 / TCON not UTF-16",
    "mp3_mojibake": "MP3: Shift-JIS 文字化け / Shift-JIS mojibake in Latin-1",
    "mp3_trailing_apev2": "MP3: 末尾の APEv2 タグ残存 / Trailing APEv2 tag",
    "flac_prepended_id3": "FLAC: 先頭の不正 ID3 ヘッダ / Prepended ID3 header",
    "flac_lowercase_genre": "FLAC: 小文字の genre= キー / Lowercase genre= key",
    "art_progressive_sof2": "Artwork: Progressive JPEG (SOF2) 非互換リスク / Progressive JPEG",
    "art_over_800px": "Artwork: 長辺 800px 超 / Exceeds 800px",
    "art_over_300kb": "Artwork: 容量 300KB 超 / Exceeds 300KB",
    "art_non_type3": "Artwork: PictureType != 3 (Front Cover 以外) / Non-Type-3 cover",
    "art_multi_embedded": "Artwork: 複数画像の埋め込み / Multiple embedded covers",
    "art_folder_fallback": "Artwork: フォルダ画像あり（未埋め込み） / Folder cover available",
}


def _detect_default_lang() -> str:
    if sys.platform == "win32":
        try:
            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            if (lang_id & 0xFF) == 0x11:
                return "ja"
        except Exception:
            pass
    return "ja" if (os.environ.get("LANG") or "").lower().startswith("ja") else "en"


def _describe_flag(code: str) -> str:
    if code.startswith("art_non_jpeg"):
        return f"Artwork: 非 JPEG ({code}) / Non-JPEG artwork"
    return ISSUE_LABELS.get(code, code)


def build_html_report(summary: Dict[str, Any], max_rows: int = 500) -> str:
    """Build a self-contained HTML diagnostic report (read-only)."""
    total = int(summary.get("total_playable", 0))
    clean = int(summary.get("clean_tracks", 0))
    repair = int(summary.get("needs_repair_tracks", 0))
    drm = int(summary.get("drm_m4p_skipped", 0))
    elapsed = float(summary.get("elapsed_sec", 0.0))
    pct = (repair / total * 100.0) if total else 0.0
    root_str = html.escape(str(summary.get("scanned_root", "")))

    issue_items: List[str] = []
    for k, v in sorted((summary.get("tag_issue_counts") or {}).items(), key=lambda x: -x[1]):
        issue_items.append(f"<li><strong>{html.escape(_describe_flag(k))}</strong>: {v} 曲 / tracks</li>")
    for k, v in sorted((summary.get("artwork_flag_counts") or {}).items(), key=lambda x: -x[1]):
        if k == "art_missing":
            continue
        issue_items.append(f"<li><strong>{html.escape(_describe_flag(k))}</strong>: {v} 曲 / tracks</li>")

    issues_html = (
        f"<ul>{''.join(issue_items)}</ul>"
        if issue_items
        else "<p class='ok-text'>構造的な非互換トラブルは検出されませんでした。 / No structural traps found.</p>"
    )

    repair_rows = [r for r in (summary.get("results") or []) if r.get("needs_repair")]
    shown_rows = repair_rows[:max_rows]
    rows_html_parts: List[str] = []
    for r in shown_rows:
        fpath = html.escape(str(r.get("file_path", "")))
        fmt = html.escape(str(r.get("file_format", "")))
        genre = html.escape(str(r.get("current_genre", "")))
        flags = ", ".join(list(r.get("tag_issues") or []) + list(r.get("artwork_flags") or []))
        rows_html_parts.append(
            f"<tr><td class='mono'>{fpath}</td><td>{fmt}</td><td>{genre}</td><td class='mono'>{html.escape(flags)}</td></tr>"
        )
    table_note = ""
    if len(repair_rows) > max_rows:
        table_note = f"<p class='muted'>※最初の {max_rows} 件を表示しています（全 {len(repair_rows)} 件）。</p>"

    table_html = (
        f"""
        <h2>要修復トラック一覧 / Tracks Needing Repair ({len(repair_rows)})</h2>
        {table_note}
        <table>
          <thead><tr><th>ファイルパス / File Path</th><th>形式 / Format</th><th>現在のジャンル / Genre</th><th>検出項目 / Flags</th></tr></thead>
          <tbody>{''.join(rows_html_parts)}</tbody>
        </table>
        """
        if repair_rows
        else ""
    )

    status_badge = (
        f"<span class='badge warn'>要修復 / Needs Repair: {repair} ({pct:.1f}%)</span>"
        if repair > 0
        else "<span class='badge ok'>すべて正常 / All Clean (0 issues)</span>"
    )

    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>FiiO DAP &amp; Snowsky Echo 互換性診断レポート (読み取り専用)</title>
<style>
  body {{ font-family: "Segoe UI", "Meiryo", sans-serif; background: #f8fafc; color: #0f172a; margin: 0; padding: 24px; line-height: 1.6; }}
  .container {{ max-width: 1080px; margin: 0 auto; }}
  .card {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 10px; padding: 18px 22px; margin-bottom: 18px; }}
  h1 {{ margin: 0 0 6px; font-size: 22px; }}
  h2 {{ margin: 0 0 10px; font-size: 17px; border-bottom: 1px solid #e2e8f0; padding-bottom: 6px; }}
  .muted {{ color: #475569; font-size: 13px; }}
  .mono {{ font-family: Consolas, monospace; font-size: 12px; word-break: break-all; }}
  .stats {{ display: flex; gap: 16px; flex-wrap: wrap; margin: 12px 0; }}
  .stat-box {{ background: #f1f5f9; border-radius: 8px; padding: 10px 16px; min-width: 150px; }}
  .stat-val {{ font-size: 22px; font-weight: 700; }}
  .badge {{ display: inline-block; padding: 4px 12px; border-radius: 999px; font-weight: 700; font-size: 13px; }}
  .badge.ok {{ background: #dcfce7; color: #166534; }}
  .badge.warn {{ background: #fef3c7; color: #92400e; }}
  .ok-text {{ color: #059669; font-weight: 700; }}
  .cta {{ background: #eff6ff; border: 2px solid #3b82f6; border-radius: 10px; padding: 18px 22px; margin-bottom: 18px; }}
  .cta a.btn {{ display: inline-block; margin: 6px 8px 6px 0; padding: 9px 16px; border-radius: 8px; background: #2563eb; color: #fff; text-decoration: none; font-weight: 700; font-size: 14px; }}
  .cta a.btn.sec {{ background: #0f172a; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ border: 1px solid #e2e8f0; padding: 7px 10px; text-align: left; vertical-align: top; }}
  th {{ background: #f1f5f9; }}
</style>
</head>
<body>
<div class="container">
  <div class="card">
    <h1>FiiO DAP &amp; Snowsky Echo 互換性診断レポート（読み取り専用）</h1>
    <p class="muted">Read-Only Compatibility Audit Report — 音楽ファイルは一切書き換えていません / No audio files were modified.</p>
    <p><strong>対象フォルダ / Target:</strong> <span class="mono">{root_str}</span></p>
    <div>{status_badge}</div>
    <div class="stats">
      <div class="stat-box"><div class="muted">再生対象曲数 / Playable</div><div class="stat-val">{total}</div></div>
      <div class="stat-box"><div class="muted">正常 / Clean</div><div class="stat-val" style="color:#059669;">{clean}</div></div>
      <div class="stat-box"><div class="muted">要修復 / Needs Repair</div><div class="stat-val" style="color:#d97706;">{repair}</div></div>
      <div class="stat-box"><div class="muted">DRM(.m4p)除外 / Skipped</div><div class="stat-val">{drm}</div></div>
      <div class="stat-box"><div class="muted">処理時間 / Elapsed</div><div class="stat-val">{elapsed:.2f}s</div></div>
    </div>
  </div>

  <div class="card">
    <h2>検出されたトラブル内訳 / Detected Issues</h2>
    {issues_html}
  </div>

  <div class="cta">
    <h2>検出された問題を安全に一括修復するには（完全版ツールパック）</h2>
    <p>
      <strong>検出された問題を自動バックアップ付きで一括修復・ジャケ写最適化・プレイリスト変換できる完全版はこちら（BOOTH ¥980 / Gumroad $9）</strong><br />
      ※Python のインストール不要（Windows 単体 GUI <code>fiio_dap_tool.exe</code> ＋ Mac/Linux 用全ソース同梱）。修復はタグ・画像のみを行い、<strong>元のジャンル名はそのまま保持</strong>されます。また、<strong>通常の microSD / USB コピーで使う場合は ADB 設定も不要</strong>です。
    </p>
    <div>
      <a class="btn" href="{auditor.BOOTH_URL}" target="_blank" rel="noopener">BOOTH で入手する（国内 ¥980 / ZIP単体）</a>
      <a class="btn" href="{auditor.GUMROAD_URL}" target="_blank" rel="noopener">Gumroad (Global $9 / GUI .exe + Source)</a>
      <a class="btn sec" href="{NOTE_URL}" target="_blank" rel="noopener">note 有料版（ツール同梱＋実機FAQ Q1〜Q9 / ¥980）</a>
      <a class="btn sec" href="{auditor.ZENN_URL}" target="_blank" rel="noopener">Zenn 無料技術解説を読む</a>
    </div>
    <p class="muted" style="margin-top:8px;">※note 有料版を購入された方は記事内から同じ ZIP をダウンロードできるため、BOOTH 版との二重購入にご注意ください。</p>
  </div>

  {f'<div class="card">{table_html}</div>' if table_html else ''}
</div>
</body>
</html>
"""


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>FiiO DAP & Snowsky Echo Checker (Read-Only)</title>
<style>
  * { box-sizing: border-box; }
  body { margin: 0; padding: 16px; font-family: "Segoe UI", "Meiryo", sans-serif; background: #f8fafc; color: #0f172a; font-size: 14px; display: flex; flex-direction: column; height: 100vh; gap: 10px; }
  .header { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }
  .header h1 { margin: 0; font-size: 18px; }
  .header p { margin: 3px 0 0; color: #475569; font-size: 12px; }
  .card { background: #fff; border: 1px solid #cbd5e1; border-radius: 10px; padding: 12px 14px; }
  .drop-zone { border: 2px dashed #3b82f6; background: #eff6ff; border-radius: 8px; padding: 14px; text-align: center; font-weight: 600; color: #1e40af; margin-bottom: 8px; }
  .drop-zone.dragover { background: #dbeafe; border-color: #1d4ed8; }
  .row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  .input-path { flex: 1; padding: 7px 10px; border: 1px solid #cbd5e1; border-radius: 7px; font-size: 13px; font-family: Consolas, monospace; }
  .btn { border: 1px solid #cbd5e1; background: #fff; color: #0f172a; padding: 8px 14px; border-radius: 8px; cursor: pointer; font-weight: 600; font-size: 13px; }
  .btn:hover:not(:disabled) { background: #f1f5f9; }
  .btn:disabled { opacity: 0.5; cursor: not-allowed; }
  .btn-primary { background: #2563eb; color: #fff; border-color: #2563eb; }
  .btn-primary:hover:not(:disabled) { background: #1d4ed8; }
  .summary-box { background: #f1f5f9; border-left: 4px solid #2563eb; border-radius: 6px; padding: 10px 12px; font-size: 13px; line-height: 1.55; }
  .summary-box.ok { background: #ecfdf5; border-left-color: #059669; }
  .summary-box.warn { background: #fffbeb; border-left-color: #d97706; }
  .cta-box { background: #eff6ff; border: 1px solid #93c5fd; border-radius: 8px; padding: 10px 12px; font-size: 12.5px; }
  .status { font-size: 12px; color: #475569; }
</style>
</head>
<body>
  <div class="header">
    <div>
      <h1 id="t_title"></h1>
      <p id="t_sub"></p>
    </div>
    <button class="btn" id="btn_lang" onclick="toggleLang()"></button>
  </div>

  <div class="card">
    <div class="drop-zone" id="drop_zone"></div>
    <div class="row">
      <input type="text" class="input-path" id="folder_input" placeholder="D:\Music" />
      <button class="btn" id="btn_browse" onclick="browseFolder()"></button>
      <button class="btn btn-primary" id="btn_scan" onclick="runScan()"></button>
    </div>
  </div>

  <div class="card" style="flex:1; display:flex; flex-direction:column; gap:10px; overflow-y:auto;">
    <div class="summary-box" id="summary_box"></div>
    <div class="row">
      <button class="btn" id="btn_report" onclick="openReport()" disabled></button>
    </div>
    <div class="cta-box" id="cta_box"></div>
  </div>

  <div class="status" id="status_bar"></div>

<script>
const I18N = {
  ja: {
    title: "FiiO DAP & Snowsky Echo 互換性チェッカー（無料・読み取り専用）",
    sub: "音楽ファイルは一切書き換えません。何曲に非互換があるか安全に診断します。",
    lang: "English",
    drop: "ここに音楽フォルダをドラッグ＆ドロップ（または「参照...」）",
    browse: "参照...",
    scan: "診断を開始する（読み取り専用）",
    report: "詳細レポート（HTML）をブラウザで開く",
    empty: "音楽フォルダを指定して「診断を開始する」を押してください。",
    running: "スキャン中です... しばらくお待ちください（ファイルは変更しません）。",
    ready: "待機中",
    no_dir: "先に有効な音楽フォルダを指定してください。",
    cta: "<strong>検出された問題を自動バックアップ付きで一括修復・ジャケ写最適化できる完全版はこちら（BOOTH ¥980 / Gumroad $9）</strong><br/>※Python不要のGUI版・元のジャンル名保持・microSDコピーならADB設定も不要です。<br/><div style='margin-top:6px;display:flex;gap:8px;flex-wrap:wrap;'><button class='btn btn-primary' onclick=\"openUrl('booth')\">BOOTH (¥980)</button><button class='btn' onclick=\"openUrl('gumroad')\">Gumroad ($9)</button><button class='btn' onclick=\"openUrl('note')\">note (¥980)</button></div>"
  },
  en: {
    title: "FiiO DAP & Snowsky Echo Compatibility Checker (Free / Read-Only)",
    sub: "Strictly read-only. Checks your music library without modifying any files.",
    lang: "日本語",
    drop: "Drag & Drop your music folder here (or click Browse)",
    browse: "Browse...",
    scan: "Start Read-Only Scan",
    report: "Open Detailed HTML Report in Browser",
    empty: "Select or drop your music folder above, then click 'Start Read-Only Scan'.",
    running: "Scanning... Please wait (no files will be modified).",
    ready: "Ready",
    no_dir: "Please select a valid music folder first.",
    cta: "<strong>Want 1-click backup-protected repair, SOF0 artwork optimization &amp; playlists? Full Tool Pack (BOOTH ¥980 / Gumroad $9)</strong><br/>No Python required, preserves your existing genres, and no ADB needed for microSD copying.<br/><div style='margin-top:6px;display:flex;gap:8px;flex-wrap:wrap;'><button class='btn btn-primary' onclick=\"openUrl('gumroad')\">Gumroad ($9)</button><button class='btn' onclick=\"openUrl('booth')\">BOOTH (¥980)</button></div>"
  }
};

let currentLang = "ja";
let isBusy = false;
let lastSummary = null;
let hasReport = false;

function applyTexts() {
  const t = I18N[currentLang];
  document.getElementById("t_title").textContent = t.title;
  document.getElementById("t_sub").textContent = t.sub;
  document.getElementById("btn_lang").textContent = t.lang;
  document.getElementById("drop_zone").textContent = t.drop;
  document.getElementById("btn_browse").textContent = t.browse;
  document.getElementById("btn_scan").textContent = t.scan;
  document.getElementById("btn_report").textContent = t.report;
  document.getElementById("cta_box").innerHTML = t.cta;
  if (!isBusy) document.getElementById("status_bar").textContent = t.ready;
  renderSummary(lastSummary);
}

function renderSummary(s) {
  const box = document.getElementById("summary_box");
  if (!s) {
    box.className = "summary-box";
    box.textContent = I18N[currentLang].empty;
    return;
  }
  const ja = currentLang === "ja";
  if (s.error) {
    box.className = "summary-box warn";
    box.textContent = "Error: " + s.error;
    return;
  }
  box.className = "summary-box " + (s.needs_repair > 0 ? "warn" : "ok");
  box.innerHTML = (ja
    ? `<strong>スキャン完了:</strong> 全 ${s.total} 曲 / 問題なし ${s.clean} 曲 / <strong>要修復 ${s.needs_repair} 曲</strong>（${s.elapsed}s）<br/>ブラウザで詳細レポートを開きました。下の「詳細レポートを開く」からいつでも再表示できます。`
    : `<strong>Scan Complete:</strong> ${s.total} tracks / Clean: ${s.clean} / <strong>Needs Repair: ${s.needs_repair}</strong> (${s.elapsed}s)<br/>Opened the detailed HTML report in your browser.`);
}

function toggleLang() {
  currentLang = currentLang === "ja" ? "en" : "ja";
  applyTexts();
}

function setDroppedPath(p) {
  document.getElementById("folder_input").value = p;
}

function setBusy(b) {
  isBusy = b;
  document.getElementById("btn_scan").disabled = b;
  document.getElementById("btn_browse").disabled = b;
  document.getElementById("status_bar").textContent = b ? I18N[currentLang].running : I18N[currentLang].ready;
}

async function browseFolder() {
  const res = await window.pywebview.api.browse_folder(document.getElementById("folder_input").value);
  if (res) document.getElementById("folder_input").value = res;
}

async function runScan() {
  const folder = document.getElementById("folder_input").value.trim();
  if (!folder) { alert(I18N[currentLang].no_dir); return; }
  setBusy(true);
  await window.pywebview.api.start_scan(folder);
}

async function openReport() {
  await window.pywebview.api.open_report();
}

async function openUrl(kind) {
  await window.pywebview.api.open_url(kind);
}

const dz = document.getElementById("drop_zone");
dz.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("dragover"); });
dz.addEventListener("dragleave", () => { dz.classList.remove("dragover"); });
dz.addEventListener("drop", () => { dz.classList.remove("dragover"); });

window.addEventListener("pywebviewready", async () => {
  const init = await window.pywebview.api.get_init_state();
  if (init.lang) currentLang = init.lang;
  if (init.initial_dir) document.getElementById("folder_input").value = init.initial_dir;
  applyTexts();
  setInterval(async () => {
    const res = await window.pywebview.api.poll_state();
    if (res.summary) {
      lastSummary = res.summary;
      hasReport = !!res.has_report;
      document.getElementById("btn_report").disabled = !hasReport;
      renderSummary(lastSummary);
    }
    if (isBusy && !res.running) setBusy(false);
  }, 150);
});
</script>
</body>
</html>
"""


class CheckerApi:
    def __init__(self, initial_dir: str = "") -> None:
        self.default_lang = _detect_default_lang()
        self.initial_dir = initial_dir
        self.running = False
        self.latest_summary: Optional[Dict[str, Any]] = None
        self.report_path: Optional[Path] = None
        self.window: Optional[webview.Window] = None

    def get_init_state(self) -> Dict[str, Any]:
        return {"lang": self.default_lang, "initial_dir": self.initial_dir}

    def poll_state(self) -> Dict[str, Any]:
        s = self.latest_summary
        self.latest_summary = None
        return {"running": self.running, "summary": s, "has_report": self.report_path is not None}

    def browse_folder(self, current: str = "") -> str:
        if not self.window:
            return ""
        start = current.strip().strip('"') or str(Path.home())
        if not Path(start).is_dir():
            start = str(Path.home())
        res = self.window.create_file_dialog(webview.FileDialog.FOLDER, directory=start)
        return str(res[0]) if res else ""

    def start_scan(self, folder_raw: str) -> None:
        if self.running:
            return
        target = Path(folder_raw.strip().strip('"'))
        if target.is_file():
            target = target.parent
        if not target.is_dir():
            self.latest_summary = {"error": f"Folder not found: {folder_raw}"}
            return
        self.running = True

        def worker() -> None:
            try:
                summary = auditor.audit_directory(target)
                report_path = Path(tempfile.gettempdir()) / "fiio_dap_audit_report.html"
                report_path.write_text(build_html_report(summary), encoding="utf-8")
                self.report_path = report_path
                webbrowser.open(report_path.as_uri())
                self.latest_summary = {
                    "total": summary["total_playable"],
                    "clean": summary["clean_tracks"],
                    "needs_repair": summary["needs_repair_tracks"],
                    "elapsed": summary["elapsed_sec"],
                }
            except Exception as exc:
                self.latest_summary = {"error": str(exc)}
            finally:
                self.running = False

        threading.Thread(target=worker, daemon=True).start()

    def open_report(self) -> None:
        if self.report_path and self.report_path.is_file():
            webbrowser.open(self.report_path.as_uri())

    def open_url(self, kind: str) -> None:
        urls = {
            "booth": auditor.BOOTH_URL,
            "gumroad": auditor.GUMROAD_URL,
            "note": NOTE_URL,
        }
        if kind in urls:
            webbrowser.open(urls[kind])


def _on_drop(window: webview.Window, e: Dict[str, Any]) -> None:
    files = (e.get("dataTransfer") or {}).get("files") or []
    if not files:
        return
    raw_path = files[0].get("pywebviewFullPath") or ""
    if not raw_path:
        return
    p = Path(raw_path)
    if p.is_file():
        p = p.parent
    window.evaluate_js(f"setDroppedPath({str(p)!r});")


def main(argv: Optional[List[str]] = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    initial = ""
    if args:
        p = Path(args[0])
        if p.is_file():
            p = p.parent
        if p.is_dir():
            initial = str(p)

    api = CheckerApi(initial_dir=initial)
    window = webview.create_window(
        "FiiO DAP & Snowsky Echo Checker (Read-Only)",
        html=HTML_PAGE,
        js_api=api,
        width=720,
        height=520,
        min_size=(600, 440),
    )
    api.window = window

    def bind_dnd(win: webview.Window) -> None:
        try:
            win.dom.document.events.drop += DOMEventHandler(lambda e: _on_drop(win, e), prevent_default=True)
        except Exception:
            pass

    webview.start(bind_dnd, window)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
