# FiiO DAP & Snowsky Echo Tag & Artwork Compatibility Auditor (Free Read-Only CLI & Windows `.exe`)

[日本語版 README はこちら (README_JA.md)](README_JA.md)

> **[Download Windows `.exe` (No Python Required) — Release v1.1.0](https://github.com/chaoslabwork/fiio-dap-tag-auditor/releases/latest)**  
> *100% read-only GUI scanner (`fiio_dap_checker.exe`). If Windows SmartScreen appears, click **"More info" -> "Run anyway"**. See [Windows Standalone Checker](#windows-standalone-checker-no-python-required) and SHA-256 details on the release page.*

**Why does your music library look spotless in iTunes, MusicBee, foobar2000, or Mp3tag—yet show `Unknown` genres or blank album covers on your FiiO Android DAP (FiiO Music) or Snowsky Echo?**

When I audited **2,669 real-world tracks** (`2,167` M4A, `416` MP3, `86` FLAC), **94.4% (2,520 tracks)** carried hidden container or encoding quirks that DAP parsers trip over.

This repository provides a **100% read-only Python scanner** (`audit_dap_library.py`) to safely check your own music library and see exactly how many tracks are affected—**without modifying a single file**.

---

## What This Free Auditor Detects

| Format | Parser Trap Detected | Why PC Players Hide It |
|---|---|---|
| **M4A (ALAC/AAC)** | Lingering `gnre` atom conflicts, interfering `----:` freeform atoms, trailing `\x00` bytes | PC apps prefer `©gen`; DAP parsers often read `gnre` or choke on NUL bytes |
| **MP3** | Non-ID3v2.3 (`v2.2`/`v2.4`), non-UTF-16 `TCON`, Shift-JIS mojibake in Latin-1, trailing `APETAGEX` (APEv2) | Strict DAP parsers expect ID3v2.3 + UTF-16 `TCON` |
| **FLAC** | Lowercase `genre=` Vorbis Comment key, prepended `ID3` header before `fLaC` | Standard tag libraries normalize keys automatically, masking lowercase `genre=` |
| **Artwork** | Progressive JPEG (`SOF2` / `0xC2`), non-JPEG (PNG/WebP), `> 800px`, `> 300KB`, `PictureType != 3` | Many embedded DAP decoders drop `SOF2` Progressive JPEGs or lag on large covers |

---

## Windows Standalone Checker (No Python Required)

Don't want to install Python or use the terminal? Download **`fiio_dap_checker.exe`** from [GitHub Releases (Latest)](https://github.com/chaoslabwork/fiio-dap-tag-auditor/releases/latest) and double-click it (100% read-only GUI scanner, zero file modification).

1. Download `fiio_dap_checker.exe` from the [Releases page](https://github.com/chaoslabwork/fiio-dap-tag-auditor/releases/latest) and double-click it.
2. On first launch, Windows SmartScreen may show **"Windows protected your PC"** (because this is an unsigned indie binary; full source code is open in this repo). Click **"More info" -> "Run anyway"**.
3. Drag & drop your music folder (or click **Browse...**) and click **Start Read-Only Scan** to view a detailed HTML report in your browser.

---

## Quick Start (Python CLI — 100% Read-Only)

```bash
git clone https://github.com/chaoslabwork/fiio-dap-tag-auditor.git
cd fiio-dap-tag-auditor
pip install -r requirements.txt

# Scan your music folder (read-only, zero file writes)
python audit_dap_library.py "D:\Music"

# Optional: export JSON summary or per-track CSV report
python audit_dap_library.py "D:\Music" --json audit_summary.json --csv audit_report.csv
```

Run unit tests:

```bash
python -m unittest test_auditor.py -v
```

---

## Want 1-Click Automated Repair + Playlists + Standalone Windows GUI `.exe`?

If the auditor finds hundreds of incompatible tracks in your library and you want to fix them safely without writing custom binary scripts:

![FiiO DAP & Snowsky Echo Tool Pack GUI](images/fiio_dap_gui_preview_en.png)

* **[Download Complete Tool Pack on Gumroad ($9 — Standalone Windows GUI `.exe` + Full Python Source)](https://chaoslab3.gumroad.com/l/wawqzzf)**
  * **No Python required on Windows:** Drag & drop your music folder onto `fiio_dap_tool.exe` (`Check -> Backup & Repair` in Tab 1 with no ADB needed for microSD copying, plus Playlist Converter in Tab 2)
  * **Automatic JSON Backup + Integrity Verification** before touching any file
  * **Japanese / Unicode Metadata Protection (`JP_CHAR_RE`)** to prevent English genre overwrites
  * **Dual Playlist Export:** FiiO Music (`.playlist.m3u8` BOM+LF) **and** Snowsky Echo (`.m3u` no-BOM+CRLF)
  * **Resumable ADB Sync:** Auto-retries `device offline` and verifies remote file sizes via `stat -c %s`

---

## Related Technical Write-Ups
* [Dev.to (EN): Fixing 'Unknown' Genres & Missing Artwork on FiiO DAPs (Android & Snowsky Echo): 4 Parser Traps from Auditing 2,669 Tracks](https://dev.to/chaoslabwork/fixing-unknown-genres-missing-artwork-on-fiio-daps-android-snowsky-echo-4-parser-traps-4mp0)
* [Zenn (JA): FiiO DAP（Android機＆Snowsky Echo）のジャンルUnknown・ジャケ写非表示を根絶！4大罠と自動同期](https://zenn.dev/chaoslabwork/articles/fiio-r7-android-dap-tag-artwork-adb-sync)


---

## Custom Local Automation & Windows `.exe` Packaging

Need a custom variation of this tool, or want to turn your own Python script into a safe, non-destructive Windows GUI `.exe` (with Dry-Run mode, automatic backups, and SHA-256 verification)?

- **Scope:** Local-only Python fixes, Dry-Run batch file/CSV tools, and PyInstaller GUI `.exe` packaging (one-time fixed fee, developed with anonymized dummy data only).
- **[Submit a Custom Tool Request (Google Form)](https://forms.gle/yQUyNP86AiFNvx8HA)** *(Form is in Japanese — browser translation & English inquiries welcome; typical reply within 24–48 hours)*
