"""Layer 1 & Layer 5 — Central production_manifest.json Manager (4 Mandatory Products / 7 Videos + 7-Section Dual Posts).

Mandatory rules:
- Every Karaoke song produces EXACTLY 4 mandatory products (7 videos):
  1. KARAOKE_ORIGINAL (16:9 + 9:16)
  2. KARAOKE_MALE     (16:9 + 9:16)
  3. KARAOKE_FEMALE   (16:9 + 9:16)
  4. INSTRUMENTAL     (16:9 ONLY, youtube_only=True, no ASS, no Facebook/Shorts)
  Missing any product => overall status = INCOMPLETE.
- Authoritative Title format:
  TÊN BÀI HÁT (Tiếng K'Ho) — NHẠC SĨ | PHIÊN BẢN
  (NO numbering, NO V7–V17/PRO2026 tags, NO book/collection name, NO translator name).
- Separate 7-section YouTube & Facebook posts (clean UTF-8, no Title repetition, Official Channels, fixed closing quote, 2 hashtag groups).
- Supports per-product lifecycle & resume/retry without losing completed products.
"""

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from . import SCHEMA_VERSION

KARAOKE_PLAYLIST = "Karaoke Thánh Ca K'Ho — KONCAUHE"
INSTRUMENTAL_PLAYLIST = "Hòa Tấu Nhạc Cụ Tây Nguyên Không Lời — KONCAUHE"
FIXED_CLOSING_QUOTE = (
    "Git kah tơngai, git kis sơnrài — Biết ý thức thời gian, biết sống với hoài niệm — "
    "Xin Đấng Emmanuel luôn ở cùng quý khán thính giả."
)
OFFICIAL_CHANNELS_BLOCK = (
    "🌐 Các kênh chính thức của KONCAUHE:\n"
    "• Website: https://koncauhe.info.vn\n"
    "• YouTube: KONCAUHE & Giữa Đại Ngàn (@koncauhechannel)\n"
    "• Facebook: Kon Cau He & DÀ DỜNG"
)

DRIVE_SUBFOLDERS = (
    "00_SOURCE",
    "01_SCORE",
    "02_AUDIO",
    "03_VISUALS",
    "04_SUBTITLES",
    "05_MANIFEST",
    "06_OUTPUT",
)

MANDATORY_PRODUCTS = (
    ("KARAOKE_ORIGINAL", "Tone Gốc", ("16:9", "9:16"), False),
    ("KARAOKE_MALE", "Tone Nam", ("16:9", "9:16"), False),
    ("KARAOKE_FEMALE", "Tone Nữ", ("16:9", "9:16"), False),
    ("INSTRUMENTAL", "Nhạc Không Lời", ("16:9",), True),
)


def format_canonical_title(song_title: str, composer: str, version_label: str) -> str:
    """Enforce: TÊN BÀI HÁT (Tiếng K'Ho) — NHẠC SĨ | PHIÊN BẢN (no numbering, no book, no translator, no V7-V17)."""
    clean_song = re.sub(r"^(?:Bài\s*\d+[\.\:\-\s]*|\d+[_\.\-\s]+)", "", str(song_title or "").strip(), flags=re.IGNORECASE)
    clean_song = re.sub(r"\b(?:V\d+|PRO2026)\b", "", clean_song, flags=re.IGNORECASE).strip(" |-")
    clean_comp = str(composer or "").strip()
    if clean_comp:
        return f"{clean_song} (Tiếng K'Ho) — {clean_comp} | {version_label}"
    return f"{clean_song} (Tiếng K'Ho) | {version_label}"


def build_product_social_posts(
    song_title: str,
    composer: str,
    version_label: str,
    key_label: str,
    ensemble: dict,
    youtube_only: bool,
) -> dict:
    """Generate strict 7-section YouTube (SEO + pinned comment) and Facebook (mobile-friendly) posts."""
    yt_title = format_canonical_title(song_title, composer, version_label)
    inst_names = ", ".join(i["name_vi"] for i in ensemble.get("instruments", [])[:6])
    ens_name = ensemble.get("ensemble_name_vi", "Hòa âm nhạc cụ truyền thống Tây Nguyên")
    song_tag = re.sub(r"[^A-Za-z0-9]", "", song_title.title())[:24] or "ThanhCaKHo"

    if youtube_only:
        yt_desc = (
            f"🎶 Bản hòa tấu nhạc cụ Tây Nguyên độc lập cho giai điệu {song_title} (nhạc sĩ {composer}), "
            f"phối khí theo biên chế {ens_name} ({inst_names}) với sắc thái mộc mạc, lắng đọng và vĩ thanh ngân dài tự nhiên.\n\n"
            f"Phiên bản **Nhạc Không Lời** (tông {key_label}) được hòa âm riêng biệt để quý khán thính giả thưởng thức, "
            f"cầu nguyện và tĩnh tâm giữa âm hưởng đại ngàn.\n\n"
            f"👉 Kính mời quý khán thính giả nhấn Thích, Chia sẻ, Đăng ký kênh và để lại cảm nhận dưới phần bình luận!\n\n"
            f"{OFFICIAL_CHANNELS_BLOCK}\n\n"
            f"{FIXED_CLOSING_QUOTE}\n\n"
            f"#KONCAUHE #HoaTauTayNguyen #NhacKhongLoi #NhacCuTayNguyen #{song_tag} #VanHoaTayNguyen\n"
            f"#CentralHighlandsMusic #InstrumentalMusic #AcousticFolk #VietnamCulture #SacredInstrumental"
        )
        return {
            "youtube_16x9": {
                "title": yt_title,
                "playlist_title": INSTRUMENTAL_PLAYLIST,
                "description": yt_desc,
                "pinned_comment": f"🎶 Kính mời quý khán thính giả cùng thưởng thức bản hòa tấu không lời {song_title} — {composer}. {FIXED_CLOSING_QUOTE}",
            }
        }

    tone_hint = {
        "Tone Gốc": f"giữ nguyên cao độ bản nhạc gốc ({key_label}), phù hợp cho cộng đoàn cùng hiệp dâng lời ca tiếng hát",
        "Tone Nam": f"được phân tích âm vực và chuyển về tông {key_label} vừa khung giọng nam, hát nhẹ nhàng và vững hơi",
        "Tone Nữ": f"được phân tích âm vực và chuyển về tông {key_label} vừa khung giọng nữ, sáng tiếng và dễ lên nốt cao",
    }.get(version_label, f"tông {key_label} dễ hát cùng gia đình và ca đoàn")

    yt_desc = (
        f"🎶 Karaoke Thánh Ca tiếng K'Ho được hòa âm riêng bằng biên chế {ens_name} ({inst_names}), "
        f"giúp quý khán thính giả và ca đoàn dễ dàng hát theo từng câu chữ tiếng K'Ho.\n\n"
        f"Phiên bản **{version_label}** của ca khúc sáng tác bởi **{composer}** {tone_hint}.\n\n"
        f"👉 Kính mời quý khán thính giả nhấn Thích, Chia sẻ, Đăng ký kênh và để lại lời cầu chúc bình an bên dưới phần bình luận!\n\n"
        f"{OFFICIAL_CHANNELS_BLOCK}\n\n"
        f"{FIXED_CLOSING_QUOTE}\n\n"
        f"#KONCAUHE #KaraokeThanhCaKHo #TiengKHo #{song_tag} #ThanhCaTayNguyen #VanHoaTayNguyen #NhacCuTayNguyen\n"
        f"#CentralHighlandsMusic #KHoHymns #SacredMusic #VietnamCulture #KaraokeHymns"
    )

    yt_shorts_title = f"{song_title} (Tiếng K'Ho) — {version_label} #Shorts #KONCAUHE #TiengKHo"[:100]
    fb_title = f"{song_title} (Tiếng K'Ho) | {version_label}"[:80]
    fb_reels_title = f"{song_title} (Tiếng K'Ho) — {version_label} #Reels #KONCAUHE #TiengKHo"[:100]

    fb_caption = (
        f"🌿 Giai điệu Thánh Ca tiếng K'Ho vang lên ấm áp giữa âm sắc mộc mạc của {inst_names}.\n\n"
        f"Kính mời quý khán thính giả cùng hát vang ca khúc **{song_title} (Tiếng K'Ho)** của nhạc sĩ **{composer}** "
        f"ở phiên bản **{version_label}** ({key_label}) — {tone_hint}.\n\n"
        f"💬 Quý khán thính giả đang tập hát từ đâu? Hãy thả tim, chia sẻ cho người thân và để lại một lời chúc bình an dưới bài viết này nhé!\n\n"
        f"{OFFICIAL_CHANNELS_BLOCK}\n\n"
        f"{FIXED_CLOSING_QUOTE}\n\n"
        f"#KONCAUHE #DaDong #KaraokeThanhCaKHo #TiengKHo #{song_tag} #VanHoaKHo #AmNhacTayNguyen\n"
        f"#CentralHighlands #KHoHeritage #SacredHymns #ReelsVietnam"
    )

    return {
        "youtube_16x9": {
            "title": yt_title,
            "playlist_title": KARAOKE_PLAYLIST,
            "description": yt_desc,
            "pinned_comment": f"🎶 Kính mời quý khán thính giả cùng hát vang {song_title} (Tiếng K'Ho) — {composer} ({version_label})! {FIXED_CLOSING_QUOTE}",
        },
        "youtube_shorts_9x16": {
            "title": yt_shorts_title,
            "playlist_title": KARAOKE_PLAYLIST,
            "description": yt_desc,
        },
        "facebook_9x16": {
            "pages": ["Kon Cau He", "DA DONG"],
            "title": fb_title,
            "reels_title": fb_reels_title,
            "caption": fb_caption,
            "post_text": fb_caption,
        },
    }


def create_production_manifest(
    song_id: str,
    song_title: str,
    composer: str,
    score_report: dict,
    ensemble: dict,
    source_pdf_drive_id: str,
    source_pdf_page: int,
    test_mode_non_public: bool = True,
) -> dict:
    """Build canonical production_manifest.json enforcing 4 mandatory products / 7 videos."""
    tones = score_report["tone_selection_report"]
    key_map = {
        "KARAOKE_ORIGINAL": tones["original_tone"]["key"],
        "KARAOKE_MALE": tones["male_tone"]["key"],
        "KARAOKE_FEMALE": tones["female_tone"]["key"],
        "INSTRUMENTAL": tones["original_tone"]["key"],
    }
    audio_file_map = {
        "KARAOKE_ORIGINAL": "Original_Tone.wav",
        "KARAOKE_MALE": "Male_Tone.wav",
        "KARAOKE_FEMALE": "Female_Tone.wav",
        "INSTRUMENTAL": "Instrumental.wav",
    }

    products: dict[str, dict] = {}
    for prod_key, ver_label, aspects, yt_only in MANDATORY_PRODUCTS:
        channels = ["yt_main", "yt_ch2"] if yt_only else ["yt_main", "yt_ch2", "yt_shorts", "fb_koncauhe", "fb_dadong"]
        videos = {}
        for asp in aspects:
            tag = "16x9" if asp == "16:9" else "9x16"
            videos[asp] = {
                "aspect": asp,
                "resolution": "1920x1080" if asp == "16:9" else "1080x1920",
                "output_filename": f"{song_id}_{prod_key}_{tag}.mp4",
                "burn_ass": not yt_only,
                "ass_filename": "" if yt_only else f"{song_id}_{prod_key}_{tag}.ass",
                "status": "PENDING",
                "drive_output_id": "",
                "ffprobe_qa": {},
                "publications": {ch: {"status": "PENDING", "video_id": "", "url": ""} for ch in channels},
            }
        products[prod_key] = {
            "product_id": f"{song_id}_{prod_key}",
            "version_label": ver_label,
            "canonical_title": format_canonical_title(song_title, composer, ver_label),
            "key": key_map[prod_key],
            "master_audio_wav": audio_file_map[prod_key],
            "youtube_only": yt_only,
            "allow_facebook_publish": not yt_only,
            "playlist_title": INSTRUMENTAL_PLAYLIST if yt_only else KARAOKE_PLAYLIST,
            "status": "PENDING",
            "videos": videos,
            "social_posts": build_product_social_posts(song_title, composer, ver_label, key_map[prod_key], ensemble, yt_only),
        }

    return {
        "schema_version": SCHEMA_VERSION,
        "song_id": song_id,
        "song_title": song_title,
        "composer": composer,
        "language": "K'Ho",
        "omit_numbering": True,
        "omit_book_source": True,
        "omit_translator": True,
        "use_shared_intro_outro": False,
        "auto_publish": not test_mode_non_public,
        "test_mode_non_public": test_mode_non_public,
        "drive_folder_layout": {sub: f"KONCAUHE_KARAOKE/{song_id}/{sub}" for sub in DRIVE_SUBFOLDERS},
        "source_pdf": {"drive_id": source_pdf_drive_id, "page": source_pdf_page},
        "score_report": score_report,
        "ensemble_arrangement": ensemble,
        "products": products,
        "qa_gates": {f"gate_{i}": {"passed": False, "details": {}} for i in range(1, 6)},
        "overall_status": "PENDING",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def evaluate_manifest_completeness(manifest: dict) -> dict:
    """Enforce 4 mandatory products / 7 videos rule: missing any => INCOMPLETE."""
    products = manifest.get("products") or {}
    missing = []
    total_videos = 0
    completed_videos = 0

    for prod_key, _, aspects, yt_only in MANDATORY_PRODUCTS:
        p = products.get(prod_key)
        if not isinstance(p, dict):
            missing.append(f"Missing product {prod_key}")
            continue
        if yt_only and (p.get("allow_facebook_publish") or "9:16" in (p.get("videos") or {})):
            missing.append(f"Policy violation: {prod_key} must be 16:9 YouTube-only")
        vids = p.get("videos") or {}
        for asp in aspects:
            total_videos += 1
            v = vids.get(asp)
            if not isinstance(v, dict):
                missing.append(f"Missing video {prod_key} {asp}")
            elif v.get("status") in ("QA_PASSED", "PUBLISHED"):
                completed_videos += 1

    complete = (len(missing) == 0) and (total_videos == 7)
    return {
        "structure_complete": complete,
        "expected_videos": 7,
        "found_videos": total_videos,
        "completed_videos": completed_videos,
        "missing": missing,
        "overall_status": "READY" if complete else "INCOMPLETE",
    }


def save_manifest(manifest: dict, path: Path) -> None:
    manifest["updated_at"] = datetime.now(timezone.utc).isoformat()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
