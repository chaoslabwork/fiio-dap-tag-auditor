#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FiiO DAP & Snowsky Echo Tag / Artwork Compatibility Auditor (Read-Only).

Strictly read-only scanner that checks M4A, MP3, and FLAC libraries for the
4 structural parser traps affecting FiiO Android DAPs (FiiO Music) and
FiiO Snowsky Echo (Echo Mini):
  1. M4A: lingering `gnre` atom conflicts, interfering `----:` freeform atoms, NUL bytes
  2. MP3: non-ID3v2.3 tags, non-UTF-16 `TCON`, Shift-JIS mojibake, trailing APEv2
  3. FLAC: lowercase `genre=` Vorbis Comment keys, prepended `ID3` headers
  4. Artwork: Progressive JPEG (`SOF2` / `0xC2`), non-JPEG, >800px, >300KB, non-Type-3

No audio files are ever modified by this script.
"""

from __future__ import annotations

import argparse
import collections
import csv
import io
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from mutagen.flac import FLAC
from mutagen.id3 import Encoding
from mutagen.mp3 import MP3
from mutagen.mp4 import Atoms, MP4
from PIL import Image

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

TARGET_EXTS = {".m4a", ".mp3", ".flac"}
DRM_EXTS = {".m4p"}
INTERFERING_FREEFORM_TOKENS = ("genre", "style", "mood", "grouping")

BOOTH_URL = "https://chaoslabwork.booth.pm/items/9421832"
GUMROAD_URL = "https://chaoslab3.gumroad.com/l/wawqzzf"
ZENN_URL = "https://zenn.dev/chaoslabwork/articles/fiio-r7-android-dap-tag-artwork-adb-sync"
DEVTO_URL = "https://dev.to/chaoslabwork/fixing-unknown-genres-missing-artwork-on-fiio-daps-android-snowsky-echo-4-parser-traps-4mp0"


def clean_str(val: Any) -> str:
    if val is None:
        return ""
    return str(val).replace("\x00", "").strip()


def check_latin1_sjis_mojibake(text: str, encoding_code: Optional[int]) -> bool:
    if encoding_code != 0 or not text:
        return False
    if all(ord(c) <= 0xFF for c in text) and any(ord(c) >= 0x80 for c in text):
        try:
            decoded = text.encode("latin-1").decode("cp932")
            return decoded != text
        except Exception:
            return False
    return False


def _decode_gnre_payload(raw_bytes: bytes) -> str:
    payload = raw_bytes[16:] if len(raw_bytes) >= 16 and raw_bytes[4:8] == b"data" else raw_bytes
    return payload.decode("utf-8", errors="replace").replace("\x00", "").strip()


def _extract_mp4_text_subatoms(raw_bytes: bytes) -> List[str]:
    texts: List[str] = []
    pos = 0
    n = len(raw_bytes)
    while pos + 16 <= n:
        sub_len = int.from_bytes(raw_bytes[pos : pos + 4], "big")
        if sub_len < 16 or pos + sub_len > n:
            break
        if raw_bytes[pos + 4 : pos + 8] == b"data":
            dtype = int.from_bytes(raw_bytes[pos + 8 : pos + 12], "big")
            payload = raw_bytes[pos + 16 : pos + sub_len]
            if dtype == 2:
                texts.append(payload.decode("utf-16-be", errors="replace"))
            else:
                texts.append(payload.decode("utf-8", errors="replace"))
        pos += sub_len
    return texts


def _read_flac_raw_genre_entries(path: Path) -> Tuple[bool, List[Tuple[str, str]]]:
    data = path.read_bytes()
    has_id3 = data[:3] == b"ID3"
    pos = 0
    if has_id3 and len(data) >= 10:
        size = (
            ((data[6] & 0x7F) << 21)
            | ((data[7] & 0x7F) << 14)
            | ((data[8] & 0x7F) << 7)
            | (data[9] & 0x7F)
        )
        pos = 10 + size

    if data[pos : pos + 4] != b"fLaC":
        return has_id3, []

    pos += 4
    entries: List[Tuple[str, str]] = []
    while pos + 4 <= len(data):
        hdr = data[pos]
        is_last = bool(hdr & 0x80)
        btype = hdr & 0x7F
        blen = int.from_bytes(data[pos + 1 : pos + 4], "big")
        pos += 4
        if btype == 4 and pos + 8 <= len(data):
            vpos = pos
            vlen = int.from_bytes(data[vpos : vpos + 4], "little")
            vpos += 4 + vlen
            if vpos + 4 <= pos + blen:
                cnt = int.from_bytes(data[vpos : vpos + 4], "little")
                vpos += 4
                for _ in range(cnt):
                    if vpos + 4 > pos + blen:
                        break
                    clen = int.from_bytes(data[vpos : vpos + 4], "little")
                    vpos += 4
                    raw_entry = data[vpos : vpos + clen].decode("utf-8", errors="replace")
                    vpos += clen
                    if "=" in raw_entry:
                        k, v = raw_entry.split("=", 1)
                        if k.lower() == "genre":
                            entries.append((k, v))
        pos += blen
        if is_last:
            break
    return has_id3, entries


def inspect_m4a_tags(path: Path) -> Dict[str, Any]:
    mp4 = MP4(str(path))
    tags = mp4.tags or {}
    raw_cgen_count = 0
    raw_gnre_count = 0
    raw_cgen_texts: List[str] = []
    with open(path, "rb") as f:
        atoms = Atoms(f)
        try:
            ilst = atoms.path(b"moov", b"udta", b"meta", b"ilst")[-1]
            for child in ilst.children or []:
                if child.name == b"\xa9gen":
                    raw_cgen_count += 1
                    ok, raw_child = child.read(f)
                    if ok:
                        raw_cgen_texts.extend(_extract_mp4_text_subatoms(raw_child))
                elif child.name == b"gnre":
                    raw_gnre_count += 1
        except KeyError:
            pass

    cgen_vals = tags.get("\xa9gen")
    current_genre = clean_str(raw_cgen_texts[0]) if raw_cgen_texts else (clean_str(cgen_vals[0]) if cgen_vals else "")
    issues: List[str] = []
    details: List[str] = []

    failed_atoms = getattr(tags, "_failed_atoms", {}) or {}
    failed_gnre = failed_atoms.get("gnre") or []
    has_gnre = ("gnre" in tags) or bool(failed_gnre) or (raw_gnre_count > 0)
    if has_gnre:
        issues.append("m4a_gnre_atom")
        if failed_gnre:
            gnre_text = _decode_gnre_payload(failed_gnre[0])
            details.append(f"raw gnre={gnre_text!r}")
            if gnre_text != current_genre:
                issues.append("m4a_gnre_mismatch")
                details.append(f"gnre({gnre_text!r}) != cgen({current_genre!r})")
        else:
            details.append(f"gnre atom present (count={raw_gnre_count})")
            if raw_cgen_texts and cgen_vals:
                non_cgen = [clean_str(v) for v in cgen_vals if clean_str(v) and clean_str(v) != current_genre]
                if non_cgen:
                    issues.append("m4a_gnre_mismatch")
                    details.append(f"gnre({non_cgen[0]!r}) != cgen({current_genre!r})")

    custom_keys = [
        k for k in tags.keys()
        if k.startswith("----:") and any(tok in k.lower() for tok in INTERFERING_FREEFORM_TOKENS)
    ]
    if custom_keys:
        issues.append("m4a_custom_genre_atom")
        details.append(f"custom atoms={custom_keys}")

    cgen_anomaly = False
    if not cgen_vals:
        cgen_anomaly = True
        details.append("©gen missing")
    else:
        if len(cgen_vals) > 1:
            cgen_anomaly = True
            details.append("©gen multi-element")
        raw_first = str(cgen_vals[0])
        if not raw_first.strip() or raw_first != raw_first.strip() or "\x00" in raw_first:
            cgen_anomaly = True
            details.append("©gen empty/whitespace/nul")
    if raw_cgen_count > 1:
        cgen_anomaly = True
        details.append("duplicate raw ©gen")
    if cgen_anomaly:
        issues.append("m4a_cgen_anomaly")

    nul_atoms = [
        k for k in ("\xa9nam", "\xa9ART", "aART", "\xa9alb")
        if any(isinstance(v, str) and "\x00" in v for v in (tags.get(k) or []))
    ]
    if nul_atoms:
        issues.append("m4a_text_nul")
        details.append(f"NUL bytes in {nul_atoms}")

    return {"file_format": "M4A", "current_genre": current_genre, "issues": issues, "details": details}


def inspect_mp3_tags(path: Path) -> Dict[str, Any]:
    mp3 = MP3(str(path))
    tags = mp3.tags
    issues: List[str] = []
    details: List[str] = []
    current_genre = ""

    if tags is None:
        issues.append("mp3_no_id3")
        details.append("No ID3 tags")
    else:
        if tags.version != (2, 3, 0):
            issues.append("mp3_not_id3v23")
            details.append(f"ID3v{tags.version[0]}.{tags.version[1]}")
        tcons = tags.getall("TCON")
        if not tcons:
            issues.append("mp3_tcon_anomaly")
            details.append("TCON missing")
        else:
            if len(tcons) > 1:
                issues.append("mp3_tcon_multi_frame")
                details.append(f"TCON frames={len(tcons)}")
            first_tcon = tcons[0]
            texts = getattr(first_tcon, "text", []) or []
            raw_tcon = str(texts[0]) if texts else ""
            enc = getattr(first_tcon, "encoding", None)
            if check_latin1_sjis_mojibake(raw_tcon, enc):
                issues.append("mp3_mojibake_cp932")
                details.append("TCON Shift-JIS in Latin-1")
            current_genre = clean_str(raw_tcon)
            if len(texts) != 1 or not raw_tcon.strip() or raw_tcon != raw_tcon.strip() or "\x00" in raw_tcon:
                issues.append("mp3_tcon_anomaly")
                details.append("TCON empty/whitespace/nul")
            if enc != Encoding.UTF16:
                issues.append("mp3_tcon_non_utf16")
                details.append(f"TCON encoding={int(enc) if enc is not None else 'None'}")

        for fid in ("TIT2", "TPE1", "TPE2", "TALB"):
            for fr in tags.getall(fid):
                enc = getattr(fr, "encoding", None)
                for txt in getattr(fr, "text", []) or []:
                    if check_latin1_sjis_mojibake(str(txt), enc) and "mp3_mojibake_cp932" not in issues:
                        issues.append("mp3_mojibake_cp932")
                        details.append(f"{fid} Shift-JIS in Latin-1")

    sz = path.stat().st_size
    if sz >= 32:
        with open(path, "rb") as f:
            f.seek(max(0, sz - 256))
            if b"APETAGEX" in f.read():
                issues.append("mp3_trailing_apev2")
                details.append("Trailing APETAGEX detected")

    return {"file_format": "MP3", "current_genre": current_genre, "issues": issues, "details": details}


def inspect_flac_tags(path: Path) -> Dict[str, Any]:
    fl = FLAC(str(path))
    vals = fl.get("genre") or []
    current_genre = clean_str(vals[0]) if vals else ""

    has_id3, raw_entries = _read_flac_raw_genre_entries(path)
    issues: List[str] = []
    details: List[str] = []

    if has_id3:
        issues.append("flac_prepended_id3")
        details.append("Prepended ID3 header present")

    if not raw_entries:
        issues.append("flac_genre_anomaly")
        details.append("GENRE missing")
    else:
        if len(raw_entries) > 1:
            issues.append("flac_multi_genre")
            details.append("Multiple genre entries")
        if any(k != "GENRE" for k, _ in raw_entries):
            issues.append("flac_lowercase_genre")
            details.append(f"Raw key casing={[k for k, _ in raw_entries]!r} != 'GENRE'")
        if any((not v.strip()) or (v != v.strip()) or ("\x00" in v) for _, v in raw_entries):
            issues.append("flac_genre_anomaly")
            details.append("Empty/whitespace/nul value")

    return {"file_format": "FLAC", "current_genre": current_genre, "issues": issues, "details": details}


def detect_jpeg_sof_mode(data: bytes) -> str:
    """Scan JPEG markers to distinguish Baseline (SOF0/1) vs Progressive (SOF2)."""
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        return ""
    i = 2
    n = len(data)
    while i + 1 < n:
        if data[i] != 0xFF:
            i += 1
            continue
        while i < n and data[i] == 0xFF:
            i += 1
        if i >= n:
            break
        marker = data[i]
        i += 1
        if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
            continue
        if marker == 0xC2:
            return "Progressive"
        if marker in (0xC0, 0xC1):
            return "Baseline"
        if marker == 0xDA:
            break
        if i + 2 > n:
            break
        seg_len = int.from_bytes(data[i : i + 2], "big")
        if seg_len < 2:
            break
        i += seg_len
    return ""


def inspect_artwork(path: Path, max_edge_px: int = 800, max_size_kb: int = 300) -> Dict[str, Any]:
    ext = path.suffix.lower()
    embed_count = 0
    primary_type: Any = None
    primary_bytes = b""

    if ext == ".flac":
        pics = list(FLAC(str(path)).pictures or [])
        embed_count = len(pics)
        if pics:
            front = next((p for p in pics if int(getattr(p, "type", 0)) == 3), pics[0])
            primary_type = int(getattr(front, "type", 0))
            primary_bytes = bytes(front.data)
    elif ext == ".mp3":
        tags = MP3(str(path)).tags
        apics = [f for k, f in (tags.items() if tags else []) if k.startswith("APIC")]
        embed_count = len(apics)
        if apics:
            front = next((f for f in apics if int(getattr(f, "type", 0)) == 3), apics[0])
            primary_type = int(getattr(front, "type", 0))
            primary_bytes = bytes(front.data)
    elif ext == ".m4a":
        covr = list((MP4(str(path)).tags or {}).get("covr") or [])
        embed_count = len(covr)
        if covr:
            primary_type = "covr"
            primary_bytes = bytes(covr[0])

    if embed_count == 0 or not primary_bytes:
        return {"status": "missing", "flags": ["art_missing"]}

    try:
        with Image.open(io.BytesIO(primary_bytes)) as img:
            img.load()
            fmt = (img.format or "").upper() or "UNKNOWN"
            w, h = img.size
    except Exception:
        return {"status": "corrupt", "flags": ["art_corrupt"]}

    flags: List[str] = []
    if fmt != "JPEG":
        flags.append(f"art_non_jpeg:{fmt}")
    elif detect_jpeg_sof_mode(primary_bytes) == "Progressive":
        flags.append("art_progressive_sof2")
    if max(w, h) > max_edge_px:
        flags.append(f"art_over_{max_edge_px}px")
    if len(primary_bytes) > max_size_kb * 1024:
        flags.append(f"art_over_{max_size_kb}kb")
    if embed_count > 1:
        flags.append("art_multi_embedded")
    if ext in (".flac", ".mp3") and primary_type != 3:
        flags.append("art_non_type3")

    return {"status": "needs_optimization" if flags else "clean", "flags": flags}


def audit_directory(music_root: Path, max_edge_px: int = 800, max_size_kb: int = 300) -> Dict[str, Any]:
    t0 = time.perf_counter()
    results: List[Dict[str, Any]] = []
    errors: List[Dict[str, str]] = []
    drm_skipped = 0

    for path in sorted(music_root.rglob("*")):
        if not path.is_file():
            continue
        ext = path.suffix.lower()
        if ext in DRM_EXTS:
            drm_skipped += 1
            continue
        if ext not in TARGET_EXTS:
            continue
        try:
            if ext == ".m4a":
                tag_info = inspect_m4a_tags(path)
            elif ext == ".mp3":
                tag_info = inspect_mp3_tags(path)
            else:
                tag_info = inspect_flac_tags(path)
            art_info = inspect_artwork(path, max_edge_px=max_edge_px, max_size_kb=max_size_kb)
            needs_repair = bool(tag_info["issues"]) or (art_info["status"] == "needs_optimization")
            results.append(
                {
                    "file_path": str(path),
                    "file_format": tag_info["file_format"],
                    "current_genre": tag_info["current_genre"],
                    "tag_issues": tag_info["issues"],
                    "artwork_status": art_info["status"],
                    "artwork_flags": art_info["flags"],
                    "needs_repair": needs_repair,
                }
            )
        except Exception as exc:
            errors.append({"file_path": str(path), "error": str(exc)})

    fmt_counts = collections.Counter(r["file_format"] for r in results)
    tag_issue_counts = collections.Counter(i for r in results for i in r["tag_issues"])
    art_flag_counts = collections.Counter(f for r in results for f in r["artwork_flags"])
    needs_repair_count = sum(1 for r in results if r["needs_repair"])
    clean_count = len(results) - needs_repair_count

    return {
        "scanned_root": str(music_root),
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "total_playable": len(results),
        "clean_tracks": clean_count,
        "needs_repair_tracks": needs_repair_count,
        "drm_m4p_skipped": drm_skipped,
        "read_errors": len(errors),
        "by_format": dict(fmt_counts),
        "tag_issue_counts": dict(tag_issue_counts),
        "artwork_flag_counts": dict(art_flag_counts),
        "results": results,
        "errors": errors,
    }


def print_summary(summary: Dict[str, Any]) -> None:
    total = summary["total_playable"]
    clean = summary["clean_tracks"]
    repair = summary["needs_repair_tracks"]
    pct = (repair / total * 100.0) if total else 0.0

    print("=" * 68)
    print(" FiiO DAP & Snowsky Echo Compatibility Audit (Read-Only)")
    print("=" * 68)
    print(f"Target folder   : {summary['scanned_root']}")
    print(f"Playable tracks : {total}  (DRM .m4p skipped: {summary['drm_m4p_skipped']})")
    print(f"Clean (DAP-safe): {clean}")
    print(f"Needs repair    : {repair} ({pct:.1f}%)")
    print(f"Elapsed         : {summary['elapsed_sec']:.2f}s")

    if summary["tag_issue_counts"]:
        print("\n[Tag Parser Traps Found]")
        for k, v in sorted(summary["tag_issue_counts"].items(), key=lambda x: -x[1]):
            print(f"  - {k}: {v}")

    if summary["artwork_flag_counts"]:
        print("\n[Artwork Issues Found]")
        for k, v in sorted(summary["artwork_flag_counts"].items(), key=lambda x: -x[1]):
            print(f"  - {k}: {v}")

    print("\n" + "-" * 68)
    if repair > 0:
        print(f"Found {repair} tracks with DAP compatibility issues (no files modified).")
        print("Want 1-click JSON-backed repair + SOF0 optimization + native playlists?")
        print(f"  -> Windows GUI (.exe) + Full Python Tool Pack (Global $9): {GUMROAD_URL}")
        print(f"  -> Windows GUI (.exe) + Full Python Tool Pack (Japan BOOTH ¥980): {BOOTH_URL}")
        print(f"  -> Technical deep-dive (EN): {DEVTO_URL}")
        print(f"  -> Technical deep-dive (JA): {ZENN_URL}")
    else:
        print("All scanned tracks are clean and DAP-compatible!")
    print("=" * 68)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only compatibility auditor for FiiO Android DAPs & Snowsky Echo."
    )
    parser.add_argument("folder", type=Path, help="Path to your music library folder")
    parser.add_argument("--max-edge", type=int, default=800, help="Max artwork long edge in px (default: 800)")
    parser.add_argument("--max-kb", type=int, default=300, help="Max artwork size in KB (default: 300)")
    parser.add_argument("--json", type=Path, default=None, help="Optional path to save JSON summary")
    parser.add_argument("--csv", type=Path, default=None, help="Optional path to save per-track CSV")
    args = parser.parse_args(argv)

    if not args.folder.is_dir():
        print(f"Error: folder not found: {args.folder}", file=sys.stderr)
        return 1

    summary = audit_directory(args.folder, max_edge_px=args.max_edge, max_size_kb=args.max_kb)
    print_summary(summary)

    if args.json is not None:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        out_json = {k: v for k, v in summary.items() if k != "results"}
        args.json.write_text(json.dumps(out_json, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Saved JSON summary: {args.json}")

    if args.csv is not None:
        args.csv.parent.mkdir(parents=True, exist_ok=True)
        with args.csv.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(
                ["file_path", "file_format", "current_genre", "tag_issues", "artwork_status", "artwork_flags", "needs_repair"]
            )
            for row in summary["results"]:
                writer.writerow(
                    [
                        row["file_path"],
                        row["file_format"],
                        row["current_genre"],
                        ";".join(row["tag_issues"]),
                        row["artwork_status"],
                        ";".join(row["artwork_flags"]),
                        row["needs_repair"],
                    ]
                )
        print(f"Saved CSV report: {args.csv}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
