#!/usr/bin/env python3
"""KONCAUHE Universal Purpose-Aware 7-Part Smart Post Generator (YouTube 16:9 & Facebook 9:16)."""
import re

BLESSING_LINE = (
    "Git kah tơngai, git kis sơnrài — Biết ý thức thời gian, biết sống với hoài niệm — "
    "Xin Đấng Emmanuel luôn ở cùng quý khán thính giả."
)

OFFICIAL_CHANNELS = (
    "🌐 Hệ thống kênh phát chính thức của KONCAUHE:\n"
    "• Website: https://koncauhe.info.vn\n"
    "• YouTube chính & YouTube Giữa Đại Ngàn: @koncauhechannel\n"
    "• Fanpage Facebook: Kon Cau He & DÀ DỜNG"
)

PURPOSE_PROFILES = {
    "karaoke": {
        "emoji_yt": "🎵🔥",
        "emoji_fb": "🌿🎵",
        "yt_intro": "Mời quý khán thính giả và các ca đoàn hòa giọng cầu nguyện cùng bản hòa âm Karaoke Thánh Ca chuẩn phụng vụ, nhạc nền không lời 48kHz Stereo kết hợp âm sắc cồng chiêng đại ngàn và phụ đề khớp từng nhịp hát.",
        "fb_intro": "Cùng lắng lòng và hòa giọng trong bản Karaoke Thánh Ca mới nhất từ núi rừng Tây Nguyên — nhạc nền rõ nhịp, phụ đề chuẩn xác giúp ca đoàn và gia đình tập hát thật thuận tiện.",
        "cta_yt": "💬 Ca đoàn và quý khán thính giả cảm thấy bản phối này có dễ bắt nhịp không? Hãy bình luận góp ý hoặc yêu cầu bài hát mới bên dưới, nhấn Thích, Chia sẻ và Đăng ký kênh kèm chuông thông báo nhé!",
        "cta_fb": "👉 Quý khán thính giả có đang tập bài này cùng ca đoàn hay gia đình không? Hãy bình luận bên dưới, thả tim, chia sẻ cho anh chị em cùng hát và theo dõi Fanpage nhé!",
        "tags_yt": "#KonCauHe #KaraokeThanhCa #JongroYang #ThanhCaKHo #ThanhCaTayNguyen #NhacPhungVu #VanHoaVietNam\n#CatholicHymns #KHoLanguage #SacredMusic #KaraokeHymns #CentralHighlandsVietnam",
        "tags_fb": "#KonCauHe #DaDong #KaraokeThanhCa #ThanhCaKHo #NhacCongGiao #TayNguyen #VanHoaBanDia\n#SacredMusic #CatholicHymns #KaraokeHymns #IndigenousHeritage #ChoirMusic",
    },
    "yalyau": {
        "emoji_yt": "📜🔥",
        "emoji_fb": "🌿📜",
        "yt_intro": "Hành trình ngược dòng ký ức truyền khẩu đại ngàn qua kho tàng truyện cổ Jơbau Yau K'Ho, giữ trọn vẹn tinh thần bản địa, âm hưởng sử thi và chiều sâu đạo lý cha ông để lại.",
        "fb_intro": "Bên ánh lửa nhà sàn dài đại ngàn, mời quý khán thính giả cùng lắng nghe câu chuyện cổ K'Ho đậm đà bản sắc truyền khẩu và triết lý sống mộc mạc của người xưa.",
        "cta_yt": "💬 Quý khán thính giả ấn tượng nhất với chi tiết nào trong câu chuyện cổ này? Hãy để lại bình luận chia sẻ cảm nhận, nhấn Thích, Chia sẻ và Đăng ký kênh để đón nghe số tiếp theo!",
        "cta_fb": "👉 Câu chuyện cổ hôm nay gợi nhắc cho quý khán thính giả kỷ niệm hay bài học nào? Hãy bình luận giao lưu, thả tim, chia sẻ và theo dõi Fanpage nhé!",
        "tags_yt": "#KonCauHe #Yalyau #TruyenCoKHo #VanHoaTayNguyen #SuThiTayNguyen #SachNoiHay #VanHoaVietNam\n#Folktales #IndigenousStorytelling #CentralHighlandsVietnam #OralHistory #CulturalHeritage",
        "tags_fb": "#KonCauHe #DaDong #Yalyau #TruyenCoTayNguyen #NguoiKHo #KeChuyenVanHoa #VanHoaBanDia\n#IndigenousFolktales #VietnamCulture #Storytelling #OralTradition #WorldHeritage",
    },
    "documentary": {
        "emoji_yt": "🎬🔥",
        "emoji_fb": "🌿🎬",
        "yt_intro": "Chuyên đề phim tài liệu và khảo cứu văn hóa chuyên sâu, hệ thống hóa tư liệu dân tộc học, lịch sử và di sản tinh thần bản địa bằng lối thuyết minh mạch lạc, giàu hình ảnh.",
        "fb_intro": "Một góc nhìn chân thực và sâu lắng về di sản văn hóa, lịch sử và ký ức đại ngàn — được biên soạn chỉn chu để lan tỏa những giá trị bền vững đến hôm nay.",
        "cta_yt": "💬 Quý khán thính giả muốn KONCAUHE thực hiện thêm chuyên đề văn hóa hay lịch sử nào tiếp theo? Hãy bình luận đề xuất bên dưới, nhấn Thích, Chia sẻ và Đăng ký kênh nhé!",
        "cta_fb": "👉 Quý khán thính giả tâm đắc nhất với tư liệu nào trong chuyên đề này? Hãy bình luận trao đổi, thả tim, chia sẻ và theo dõi Fanpage để đón xem các chuyên đề mới!",
        "tags_yt": "#KonCauHe #PhimTaiLieuVanHoa #DiSanVanHoa #VanHoaTayNguyen #LichSuVanHoa #VanHoaVietNam\n#CulturalDocumentary #IndigenousHeritage #VietnamHistory #Ethnography #WorldCultures",
        "tags_fb": "#KonCauHe #DaDong #PhimTaiLieu #DiSanTayNguyen #VanHoaBanDia #KhamPhaVanHoa #VanHoaVietNam\n#Documentary #CulturalPreservation #CentralHighlands #HeritageStorytelling",
    },
    "academic": {
        "emoji_yt": "🎓🔥",
        "emoji_fb": "📘🌿",
        "yt_intro": "Chuyên mục phân tích chuyên sâu, hệ thống hóa luận điểm khoa học, ngôn ngữ học và nghiên cứu văn hóa với cấu trúc chặt chẽ, rõ ràng và giàu giá trị tham khảo.",
        "fb_intro": "Tổng hợp cô đọng những phát hiện, góc nhìn học thuật và giá trị tư tưởng cốt lõi — trình bày mạch lạc, dễ tiếp cận cho mọi quý khán thính giả quan tâm nghiên cứu.",
        "cta_yt": "💬 Quý khán thính giả có góc nhìn học thuật hay câu hỏi trao đổi thêm về chủ đề này không? Hãy bình luận bên dưới, nhấn Thích, Chia sẻ và Đăng ký kênh để cùng thảo luận!",
        "cta_fb": "👉 Điểm phân tích nào trong bài hôm nay khiến quý khán thính giả suy ngẫm nhiều nhất? Hãy bình luận chia sẻ quan điểm, thả tim và theo dõi Fanpage nhé!",
        "tags_yt": "#KonCauHe #NghienCuuVanHoa #HocThuat #NgonNguHoc #VanHoaVietNam #TriThuc\n#AcademicResearch #CulturalStudies #Linguistics #KnowledgeSharing #VietnameseCulture",
        "tags_fb": "#KonCauHe #DaDong #HocThuat #NghienCuu #NgonNguBanDia #TriThucVanHoa #VanHoaVietNam\n#CulturalStudies #ResearchInsights #LanguagePreservation #Education",
    },
    "spiritual": {
        "emoji_yt": "🕊️🔥",
        "emoji_fb": "🌿🕊️",
        "yt_intro": "Không gian lắng đọng tâm hồn qua những suy niệm đức tin, hành hương và bài giảng gần gũi, giúp quý khán thính giả tìm thấy bình an và ánh sáng nâng đỡ giữa nhịp sống hằng ngày.",
        "fb_intro": "Dành ít phút tĩnh lặng trong ngày để lắng nghe lời suy niệm nhẹ nhàng, sâu lắng — tiếp thêm niềm hy vọng và bình an cho tâm hồn giữa những bộn bề cuộc sống.",
        "cta_yt": "💬 Lời suy niệm nào trong bài hôm nay chạm đến lòng quý khán thính giả nhất? Hãy bình luận chia sẻ, nhấn Thích, Chia sẻ đến người thân và Đăng ký kênh nhé!",
        "cta_fb": "👉 Chúc quý khán thính giả một ngày thật bình an! Hãy bình luận chia sẻ tâm tình, thả tim, lan tỏa video ý nghĩa này và theo dõi Fanpage nhé!",
        "tags_yt": "#KonCauHe #SuyNiem #HanhHuong #DucTinVaCuocSong #BinhAnTamHon #PodcastCongGiao\n#SpiritualReflection #FaithAndCulture #PeacefulMind #ChristianReflection #Storytelling",
        "tags_fb": "#KonCauHe #DaDong #SuyNiemMoiNgay #DucTin #BinhAn #CongGiaoVietNam #HanhHuong\n#DailyReflection #FaithJourney #SpiritualPeace #CatholicCulture",
    },
    "poetry": {
        "emoji_yt": "✒️🔥",
        "emoji_fb": "🌿✒️",
        "yt_intro": "Thưởng thức giai điệu ngôn từ giàu nhạc tính qua thơ ca, văn vần và lời nói vần truyền thống pơndik — nơi cảm xúc, hình ảnh và nhịp điệu quê hương hòa quyện sâu lắng.",
        "fb_intro": "Lắng nghe những vần thơ và lời nói vần đậm chất trữ tình — từng câu chữ vang lên như hơi thở của gió rừng và ký ức quê hương dịu êm.",
        "cta_yt": "💬 Quý khán thính giả yêu thích câu thơ hay hình ảnh nào nhất trong tác phẩm này? Hãy bình luận bên dưới, nhấn Thích, Chia sẻ và Đăng ký kênh nhé!",
        "cta_fb": "👉 Vần thơ nào hôm nay chạm đến cảm xúc của quý khán thính giả? Hãy bình luận chia sẻ, thả tim và theo dõi Fanpage để đón nghe thêm nhiều tác phẩm mới!",
        "tags_yt": "#KonCauHe #ThoCa #VanVan #Pondik #NgheThuatNgonTu #VanHoaVietNam #DocTho\n#VietnamesePoetry #OralPoetry #SpokenWord #CulturalArt #Storytelling",
        "tags_fb": "#KonCauHe #DaDong #ThoCaVietNam #VanVanBanDia #CamXuc #NgheThuat #VanHoaTayNguyen\n#PoetryLovers #SpokenWord #IndigenousArt #VietnameseCulture",
    },
    "audiostory": {
        "emoji_yt": "🎧🔥",
        "emoji_fb": "🌿🎧",
        "yt_intro": "Mời quý khán thính giả lắng nghe trọn vẹn tập sách nói giàu cảm xúc, gìn giữ nguyên vẹn chiều sâu tác phẩm và nét đẹp văn hóa — tâm linh của đại ngàn Tây Nguyên.",
        "fb_intro": "Tạm gác lại những bộn bề thường nhật để lắng nghe kỳ sách nói mới nhất trên KONCAUHE — nơi ký ức cha ông, văn hóa bản địa và hành trình tìm kiếm chân lý hòa quyện sâu sắc.",
        "cta_yt": "💬 Quý khán thính giả ấn tượng nhất với chi tiết nào trong kỳ phát sóng này? Hãy để lại bình luận chia sẻ cảm nhận, nhấn Thích, Chia sẻ và Đăng ký kênh kèm chuông thông báo nhé!",
        "cta_fb": "👉 Quý khán thính giả cảm nhận thế nào về câu chuyện trong kỳ này? Hãy bình luận bên dưới, thả tim, chia sẻ video và theo dõi Fanpage để không bỏ lỡ kỳ kế tiếp!",
        "tags_yt": "#KonCauHe #SachNoiHay #SachNoiVanHoa #TruyenKeAmThanh #VanHoaTayNguyen #NguoiKHo #VanHoaVietNam #AudioBookVN\n#IndigenousCulture #CentralHighlandsVietnam #KHoHeritage #VietnameseStorytelling #AudiobookSeries #Storytelling",
        "tags_fb": "#KonCauHe #DaDong #SachNoi #AudioStory #VanHoaKHo #TayNguyen #VanHoaBanDia #KyUcChaOng #VanHoaVietNam\n#IndigenousHeritage #CentralHighlands #VietnamCulture #AudioStorytelling #CulturalPreservation",
    },
}

FORBIDDEN_REPLACEMENTS = [
    (re.compile(r"\b(dân tộc thiểu số|dân tộc ít người|người dân tộc)\b", re.IGNORECASE), "người bản địa"),
    (re.compile(r"\bđồng bào\b", re.IGNORECASE), "người bản xứ"),
    (re.compile(r"\bđộc giả\b", re.IGNORECASE), "quý khán thính giả"),
    (re.compile(r"\bthầy\b", re.IGNORECASE), "tác giả"),
]


def detect_purpose(purpose_hint: str = "", title: str = "", body: str = "") -> str:
    blob = f"{purpose_hint} {title} {body}".lower()
    if any(k in blob for k in ["karaoke", "jongro", "jơngrơ", "thánh ca", "ca tụng", "music"]):
        return "karaoke"
    if any(k in blob for k in ["yalyau", "truyện cổ", "jơbau", "sử thi"]):
        return "yalyau"
    if any(k in blob for k in ["tài liệu", "chuyên đề", "documentary", "khảo cứu", "lịch sử"]):
        return "documentary"
    if any(k in blob for k in ["học thuật", "nghiên cứu", "luận văn", "ngôn ngữ", "tiếng mẹ đẻ", "chicago"]):
        return "academic"
    if any(k in blob for k in ["suy niệm", "hành hương", "bài giảng", "phụng vụ", "tin mừng", "cầu nguyện"]):
        return "spiritual"
    if any(k in blob for k in ["thơ", "pơndik", "văn vần", "ndri", "thi ca"]):
        return "poetry"
    return "audiostory"


def sanitize_forbidden(text: str) -> str:
    cleaned = text or ""
    for pattern, repl in FORBIDDEN_REPLACEMENTS:
        cleaned = pattern.sub(repl, cleaned)
    cleaned = re.sub(r"(?i)^\s*hashtag\s*đề\s*xuất\s*:\s*", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"(?i)^\s*tiêu\s*đề\s*:\s*", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"https?://(www\.)?google\.com/url\?[^\s]+", "https://koncauhe.info.vn", cleaned)
    return cleaned.strip()


def clean_youtube_title(raw_title: str, max_len: int = 98) -> str:
    title = sanitize_forbidden(raw_title or "")
    title = re.sub(r"\s+", " ", title).strip()
    title = re.sub(r"\s*[\|\-—:]+\s*(KONCAUHE)?\s*$", "", title, flags=re.IGNORECASE).strip()
    if len(title) <= max_len:
        return title
    cut = title[:max_len].rsplit(" ", 1)[0].rstrip(" |—-:,;(")
    if "(" in cut and ")" not in cut:
        cut = cut.rsplit("(", 1)[0].rstrip(" |—-:,;")
    return cut


def is_complete_post(body: str) -> bool:
    if not body or len(body.strip()) < 400:
        return False
    return all([
        "koncauhe.info.vn" in body.lower(),
        "@koncauhechannel" in body.lower(),
        "git kah tơngai" in body.lower(),
        "#" in body,
    ])


def enforce_post_content(
    title: str,
    description: str,
    platform: str = "youtube",
    prev_chapter: str = "",
    next_chapter: str = "",
    summary_hint: str = "",
    purpose: str = "",
) -> tuple:
    safe_title = clean_youtube_title(title, max_len=98 if platform == "youtube" else 140)
    body = sanitize_forbidden(description or "")
    if is_complete_post(body):
        return safe_title, body

    p_key = detect_purpose(purpose, safe_title, f"{summary_hint} {body}")
    prof = PURPOSE_PROFILES[p_key]
    is_fb = platform.lower() == "facebook"
    emoji = prof["emoji_fb"] if is_fb else prof["emoji_yt"]
    lead_title = safe_title if re.match(r"^[^\w\s]", safe_title) else f"{emoji} {safe_title}"
    if not is_fb and len(lead_title) > 98:
        lead_title = clean_youtube_title(lead_title, max_len=98)

    prev_txt = f"Tiếp nối mạch nội dung từ {sanitize_forbidden(prev_chapter)}, " if prev_chapter else ""
    core_intro = sanitize_forbidden(summary_hint) if summary_hint else (prof["fb_intro"] if is_fb else prof["yt_intro"])
    next_txt = (
        f"⏭️ Đón xem tiếp theo: **{sanitize_forbidden(next_chapter)}** để tiếp tục hành trình cùng KONCAUHE."
        if next_chapter
        else "⏭️ Quý khán thính giả hãy đón chờ các kỳ Sách, Karaoke Thánh Ca và chuyên đề mới nhất được phát sóng liên tục 16 khung giờ mỗi ngày trên KONCAUHE."
    )
    cta = prof["cta_fb"] if is_fb else prof["cta_yt"]
    tags = prof["tags_fb"] if is_fb else prof["tags_yt"]

    rebuilt = (
        f"{lead_title}\n\n"
        f"{prev_txt}{core_intro}\n\n"
        f"{next_txt}\n\n"
        f"{cta}\n\n"
        f"{OFFICIAL_CHANNELS}\n\n"
        f"{BLESSING_LINE}\n\n"
        f"{tags}"
    )
    return lead_title, sanitize_forbidden(rebuilt)
