import os
#!/usr/bin/env python3
import json
from pathlib import Path

PROFILE_LOCAL = Path("/home/its/KonCauHeAuto/media_fx_profile.json")
DRIVE_FOLDERS = [
    "19MD5Tmy-DTc8nbe2AMH3k8wZ1YQqbRwU",  # social-media-automation/05_System_Keywords
    "1d9JnfExC9hc0S9PTzzkVjdQKF5qcUZfw",  # KONCAUHE_YT_FB/05_System_Keywords
]

GEMINI_OPTIONS = {
    "gemini_auto_pipeline": {
        "name": "Tự động điều phối chuẩn Gemini (Khuyên dùng)",
        "short": "Tự nhận diện đầu sách, chia kỳ, tạo ảnh minh họa và giọng đọc.",
        "detail": "Hệ thống tự đọc mục lục sách nguồn, chia kỳ tuần tự không cắt xén nội dung, tự tạo ảnh minh họa phù hợp văn hóa bản địa và ghép trọn bộ video.",
        "specs": "Động cơ: Gemini Native | Chi phí API: 0đ | Quy trình: 4 chặng tự động",
        "best_for": "AudioStory, Yalyau, Hành Hương, chạy tự động 8 khung giờ/ngày",
    },
    "gemini_brand_intro_outro": {
        "name": "Ghép Intro/Outro Chung từ 00_Brand_Assets",
        "short": "Tự động chèn Intro 7s & Outro 7s có cồng chiêng chuẩn nhận diện.",
        "detail": "Lấy trực tiếp tệp Master Intro/Outro chính thức (16:9 và 9:16) kèm logo KONCAUHE.INFO.VN và âm thanh cồng chiêng Tây Nguyên, đảm bảo đồng nhất mọi tập.",
        "specs": "Intro 7s + Outro 7s | Đồng bộ 16:9 & 9:16",
        "best_for": "Tất cả video xuất bản chính thức trên YouTube và Facebook",
    },
    "gemini_khomain_pronunciation": {
        "name": "Chuẩn hóa phát âm K'Ho [khomain]",
        "short": "Áp dụng quy tắc phát âm tiếng K'Ho chuẩn xuyên suốt toàn bộ kỳ.",
        "detail": "Tự động rà soát và phiên âm chuẩn SIL/khomain cho các danh từ, địa danh và lời thoại tiếng K'Ho trước khi tổng hợp giọng đọc, tránh đọc sai ngữ âm.",
        "specs": "Chuẩn ngữ âm: khomain-m / SIL | Giọng đọc chuẩn miền Bắc",
        "best_for": "Yalyau (Truyện cổ K'Ho), AudioStory Tây Nguyên, Học Thuật",
    },
    "gemini_ffmpeg_audio_clean": {
        "name": "Hậu kỳ âm thanh FFmpeg -16 LUFS & Auto-Ducking",
        "short": "Cân bằng âm lượng phát sóng và tự hạ nhạc nền khi có giọng đọc.",
        "detail": "Giữ nguyên hình ảnh do Gemini dựng nhưng chạy thêm lớp tinh chỉnh âm thanh FFmpeg để lọc tạp âm, làm ấm giọng đọc và cân âm lượng đồng đều cho quý khán thính giả.",
        "specs": "Loudness: -16 LUFS | Auto-Ducking: -14 dB | AAC 192 kbps",
        "best_for": "Mọi video Gemini cần âm thanh êm, đều và rõ giọng hơn",
    },
    "gemini_dual_ratio_publish": {
        "name": "Xuất song song 16:9 (YouTube) & 9:16 (Facebook/Shorts)",
        "short": "Tạo đủ 2 tỷ lệ khung hình để đẩy đồng bộ đa nền tảng.",
        "detail": "Tự động dựng bản ngang Full HD 16:9 cho YouTube và bản dọc 9:16 cho Facebook Reels/YouTube Shorts trong cùng một đợt chạy, không cần thao tác lại.",
        "specs": "1920x1080 (16:9) + 1080x1920 (9:16) | Đẩy khung giờ vàng",
        "best_for": "Phủ sóng đồng thời kênh YouTube và 2 trang Facebook",
    },
    "gemini_synced_subtitles": {
        "name": "Chèn phụ đề chạy đồng bộ theo giọng đọc",
        "short": "Hiển thị phụ đề tiếng Việt/K'Ho rõ nét theo nhịp đọc.",
        "detail": "Tự động căn mốc thời gian từng câu để hiển thị phụ đề rõ ràng, dễ theo dõi trên cả màn hình điện thoại lẫn TV.",
        "specs": "Phụ đề đồng bộ câu | Viền chữ tương phản cao",
        "best_for": "Video học thuật, truyện cổ K'Ho, Shorts/Reels xem không bật tiếng",
    },
}

REMOTION_STYLES = {
    "tay_nguyen_25d": {
        "name": "Tây Nguyên 2.5D Hạt Sáng",
        "short": "Nền ấm hổ phách, hạt sáng lơ lửng 2.5D, sóng cồng chiêng.",
        "detail": "Tạo chiều sâu không gian 2.5D với các hạt sáng vàng ấm chuyển động nhẹ nhàng, viền khung bản sắc Tây Nguyên và thanh sóng âm nhịp điệu.",
        "specs": "Remotion React 2.5D | 30fps | Composition: TitleCard16x9 / ShortsCard9x16",
        "best_for": "AudioStory Tây Nguyên, Văn hóa người bản địa",
        "composition_16x9": "TitleCard16x9",
        "composition_9x16": "ShortsCard9x16",
    },
    "book_page_3d": {
        "name": "Lật Trang Sách 3D Cổ Điển",
        "short": "Khung trang sách giấy cổ, vệt sáng theo chương mục.",
        "detail": "Mô phỏng trang sách mở với hiệu ứng lật trang mượt, nổi bật tên sách, số kỳ và tiêu đề đề mục giúp quý khán thính giả theo dõi mạch đọc dễ dàng.",
        "specs": "Remotion 3D Perspective | Tông giấy cổ ấm | Chữ serif thanh lịch",
        "best_for": "AudioStory dài kỳ, Đọc sách nguyên bản nhiều chương",
        "composition_16x9": "TitleCard16x9",
        "composition_9x16": "ShortsCard9x16",
    },
    "folk_parallax": {
        "name": "Tranh Dân Gian 2.5D Parallax",
        "short": "Tách lớp tiền cảnh - hậu cảnh chuyển động chiều sâu.",
        "detail": "Tách bức minh họa thành nhiều lớp chuyển động lệch tốc độ (Parallax) tạo cảm giác sống động như sách tranh nổi mà không làm rối mắt.",
        "specs": "Remotion Multi-layer Parallax | Chuyển động chậm êm dịu",
        "best_for": "Yalyau – Truyện cổ K'Ho, truyện dân gian",
        "composition_16x9": "TitleCard16x9",
        "composition_9x16": "ShortsCard9x16",
    },
    "karaoke_glow": {
        "name": "Karaoke Chạy Chữ Phát Sáng",
        "short": "Lời chạy đồng bộ giọng/nhạc có viền sáng và sóng nhịp.",
        "detail": "Hiển thị lời bài hát chạy sáng theo từng chữ/câu khớp nhịp vocal, kết hợp thanh phổ âm thanh (Audio Visualizer) nhảy theo giai điệu.",
        "specs": "Remotion Lyric Sync Glow | Sóng nhạc thời gian thực",
        "best_for": "Music Master, Thánh ca, Dân ca K'Ho",
        "composition_16x9": "TitleCard16x9",
        "composition_9x16": "ShortsCard9x16",
    },
    "sacred_candle": {
        "name": "Hành Hương Ánh Nến Tĩnh Lặng",
        "short": "Ánh nến vàng dịu, tia sáng trên cao, chuyển cảnh mờ chậm.",
        "detail": "Tạo bầu không khí trang nghiêm, tĩnh lặng với ánh sáng nến lung linh rất nhẹ, tia sáng dịu từ trên cao và nhịp chuyển cảnh chậm rãi.",
        "specs": "Remotion Warm Volumetric Glow | Chuyển cảnh Cross-fade chậm",
        "best_for": "Hành Hương, Suy Niệm, Linh Đạo",
        "composition_16x9": "TitleCard16x9",
        "composition_9x16": "ShortsCard9x16",
    },
    "cinema_doc": {
        "name": "Điện Ảnh Tư Liệu",
        "short": "Tông phim trầm ấm, chữ chân thanh lịch, zoom Ken Burns.",
        "detail": "Phong cách phim tài liệu điện ảnh với chuyển động máy quay đẩy/kéo chậm (Ken Burns), bảng chú thích gọn gàng và tỷ lệ chữ chuẩn phòng chiếu.",
        "specs": "Remotion Ken Burns + Lower-third | Tông màu tư liệu trầm",
        "best_for": "Học Thuật, Lịch Sử, Tư Liệu Văn Hóa",
        "composition_16x9": "TitleCard16x9",
        "composition_9x16": "ShortsCard9x16",
    },
    "modern_tech": {
        "name": "Hiện Đại Sắc Nét",
        "short": "Thẻ kính mờ glassmorphism, đường quét sáng, phụ đề rõ nét.",
        "detail": "Bố cục thẻ hiện đại, đường nét tối giản sắc sảo, tiêu đề nổi bật tức thì giúp truyền tải thông tin nhanh và mạch lạc.",
        "specs": "Remotion Glassmorphism UI | Chuyển động gọn dứt khoát",
        "best_for": "Thuyết Minh, Tin Tức, Thông Báo Cộng Đồng",
        "composition_16x9": "TitleCard16x9",
        "composition_9x16": "ShortsCard9x16",
    },
    "shorts_punch": {
        "name": "Shorts / Reels 9:16 Bắt Mắt",
        "short": "Chữ to bật nảy 3-5 từ/nhịp, thanh tiến trình ở đáy.",
        "detail": "Tối ưu giữ chân người xem 3 giây đầu trên màn hình dọc với cụm chữ lớn bật nảy theo nhịp nói, điểm nhấn màu nóng và thanh tiến trình rõ ràng.",
        "specs": "Remotion 9:16 Dynamic Captions | Tối ưu hiển thị di động",
        "best_for": "YouTube Shorts, Facebook Reels, TikTok",
        "composition_16x9": "TitleCard16x9",
        "composition_9x16": "ShortsCard9x16",
    },
}

AUDIO_MODES = {
    "autoduck_gong": {
        "name": "Auto-Ducking + Cồng Chiêng",
        "short": "Nhạc nền tự hạ -14dB khi có giọng đọc, chuẩn -16 LUFS.",
        "detail": "Tự động phát hiện đoạn có giọng nói để hạ nhạc nền xuống -14dB và tự nâng êm khi ngừng lời, kết hợp âm cồng chiêng Tây Nguyên ở điểm mở/kết.",
        "specs": "Chuẩn âm lượng: -16 LUFS | Auto-Duck: -14 dB | AAC 192 kbps",
        "best_for": "AudioStory Tây Nguyên, Shorts/Reels kể chuyện",
        "lufs": -16,
        "duck_db": -14,
        "bitrate": "192k",
        "af": "highpass=f=75,afftdn=nf=-25,acompressor=threshold=-18dB:ratio=3,loudnorm=I=-16:TP=-1.5:LRA=11",
    },
    "voice_warm_studio": {
        "name": "Giọng Đọc Phòng Thu Ấm",
        "short": "Khử ồn nền, nâng dải ấm giọng đọc, chuẩn -16 LUFS.",
        "detail": "Lọc sạch tiếng ù nền tần số thấp, tăng độ ấm tự nhiên vùng 220Hz và tăng độ rõ phụ âm vùng 3.2kHz giúp nghe lâu không mỏi tai.",
        "specs": "EQ ấm 220Hz (+2.5dB) & rõ lời 3.2kHz (+2dB) | -16 LUFS | 192 kbps",
        "best_for": "AudioStory sách dài kỳ, Thuyết Minh, Podcast",
        "lufs": -16,
        "duck_db": -15,
        "bitrate": "192k",
        "af": "highpass=f=80,equalizer=f=220:t=q:w=1.2:g=2.5,equalizer=f=3200:t=q:w=1.5:g=2,loudnorm=I=-16:TP=-1.5:LRA=9",
    },
    "story_sfx_cinematic": {
        "name": "Kể Chuyện Điện Ảnh (SFX)",
        "short": "Auto-ducking sâu -18dB kèm lớp âm thanh môi trường dịu.",
        "detail": "Tách rõ không gian giữa giọng kể chính và lớp âm thanh môi trường núi rừng/suối/gió nhẹ, hạ nền sâu -18dB để câu chuyện giàu hình ảnh âm thanh.",
        "specs": "Auto-Duck sâu: -18 dB | Nén dải động 3.5:1 | -16 LUFS",
        "best_for": "Yalyau – Truyện cổ K'Ho, truyện kể có bối cảnh thiên nhiên",
        "lufs": -16,
        "duck_db": -18,
        "bitrate": "192k",
        "af": "highpass=f=70,acompressor=threshold=-20dB:ratio=3.5,loudnorm=I=-16:TP=-1.5:LRA=12",
    },
    "music_hifi_master": {
        "name": "Âm Nhạc Hi-Fi Stereo",
        "short": "Giữ trọn độ rộng Stereo và dải động nhạc cụ, -14 LUFS.",
        "detail": "Không nén cắt dải trầm hay dải cao của nhạc cụ, giữ nguyên trường âm Stereo rộng và độ chi tiết vocal ở bitrate cao 256 kbps.",
        "specs": "Chuẩn nhạc: -14 LUFS | True Peak -1.0 dB | AAC 256 kbps Stereo",
        "best_for": "Music Master, MV Ca Nhạc, Thánh Ca, Dân Ca K'Ho",
        "lufs": -14,
        "duck_db": 0,
        "bitrate": "256k",
        "af": "loudnorm=I=-14:TP=-1.0:LRA=9",
    },
    "ambient_sacred": {
        "name": "Không Gian Tĩnh Lặng",
        "short": "Vang nhẹ trang nghiêm kết hợp nhạc nền trầm êm.",
        "detail": "Thêm độ vang phòng thờ cực nhẹ (subtle reverb) tạo cảm giác sâu lắng, kết hợp nhạc nền trầm ấm nhẹ nhàng.",
        "specs": "Vang nhẹ 35ms (18%) | -16 LUFS | AAC 192 kbps",
        "best_for": "Hành Hương, Suy Niệm, Đọc Kinh",
        "lufs": -16,
        "duck_db": -16,
        "bitrate": "192k",
        "af": "highpass=f=80,aecho=0.8:0.88:35:0.18,loudnorm=I=-16:TP=-1.5:LRA=11",
    },
    "voice_pure_clean": {
        "name": "Thuần Giọng Đọc Sạch (Không nhạc nền)",
        "short": "Lọc tạp âm, chuẩn giọng -16 LUFS, không chèn BGM.",
        "detail": "Tắt hoàn toàn nhạc nền, tập trung khử nhiễu sâu và giữ giọng nói trong trẻo tuyệt đối để nghe rõ từng âm tiết và phát âm K'Ho.",
        "specs": "Khử ồn sâu -28dB | Không BGM | -16 LUFS | 192 kbps",
        "best_for": "Học Thuật, Từ Điển, Giảng Dạy Ngôn Ngữ K'Ho",
        "lufs": -16,
        "duck_db": -99,
        "bitrate": "192k",
        "af": "highpass=f=85,afftdn=nf=-28,loudnorm=I=-16:TP=-1.5:LRA=8",
    },
}

FFMPEG_PRESETS = {
    "hd_balanced_warm": {
        "name": "Full HD Cân Bằng Màu Ấm",
        "short": "CRF 20, preset medium, màu ấm dịu cho YouTube 16:9.",
        "detail": "Cân bằng tối ưu giữa chất lượng hình ảnh sắc nét, tông màu ấm dễ chịu và tốc độ render ổn định trên GitHub Actions.",
        "specs": "H.264 | CRF 20 | Preset: medium | Contrast 1.04 / Saturation 1.08",
        "best_for": "AudioStory, Thuyết Minh, Học Thuật (Chuẩn dùng hàng ngày)",
        "crf": 20,
        "preset": "medium",
        "vf": "eq=contrast=1.04:saturation=1.08:brightness=0.01",
    },
    "cinema_film_grade": {
        "name": "Màu Phim Điện Ảnh",
        "short": "CRF 18, preset slow, khử nhiễu mịn, vignette điện ảnh.",
        "detail": "Nâng chiều sâu màu sắc như phim chiếu rạp, khử nhiễu hình ảnh mịn và phủ viền tối nhẹ (vignette) tập trung ánh nhìn vào trung tâm.",
        "specs": "H.264 | CRF 18 | Preset: slow | Denoise + Vignette điện ảnh",
        "best_for": "Hành Hương, Phim Tư Liệu, Tập đặc biệt",
        "crf": 18,
        "preset": "slow",
        "vf": "hqdn3d=1.5:1.5:6:6,eq=contrast=1.07:saturation=1.05,vignette=PI/5",
    },
    "shorts_fast_vivid": {
        "name": "Shorts/Reels Rực Rỡ Nhanh",
        "short": "CRF 21, preset veryfast, tươi màu và sắc nét trên di động.",
        "detail": "Tăng nhẹ độ tươi màu và độ sắc nét viền chữ (unsharp) để nổi bật trên màn hình điện thoại nhỏ, đồng thời mã hóa cực nhanh.",
        "specs": "H.264 | CRF 21 | Preset: veryfast | Saturation 1.14 + Unsharp",
        "best_for": "YouTube Shorts, Facebook Reels 9:16",
        "crf": 21,
        "preset": "veryfast",
        "vf": "eq=contrast=1.06:saturation=1.14,unsharp=5:5:0.6:5:5:0.0",
    },
    "archival_master": {
        "name": "Lưu Trữ Master Cao Nhất",
        "short": "CRF 16, preset slow, giữ tối đa chi tiết cho MV/nhạc.",
        "detail": "Chế độ mã hóa gần như không suy hao (visually lossless), giữ trọn chi tiết chuyển màu mịn và hạt sáng 2.5D khi upload lên YouTube.",
        "specs": "H.264 | CRF 16 | Preset: slow | Độ chi tiết cao nhất",
        "best_for": "Music Master, MV Ca Nhạc, Bản lưu trữ gốc",
        "crf": 16,
        "preset": "slow",
        "vf": "eq=contrast=1.03:saturation=1.06",
    },
    "vintage_sepia_soft": {
        "name": "Hoài Cổ Tư Liệu Xưa",
        "short": "CRF 20, preset medium, ánh màu giấy cổ dịu mắt.",
        "detail": "Pha nhẹ sắc ấm hổ phách cổ điển và giảm nhẹ độ bão hòa gắt, tạo cảm giác trầm mặc rất hợp với truyện cổ và tư liệu lịch sử.",
        "specs": "H.264 | CRF 20 | Preset: medium | ColorBalance ấm cổ điển",
        "best_for": "Yalyau – Truyện cổ K'Ho, Hồi ký, Tư liệu xưa",
        "crf": 20,
        "preset": "medium",
        "vf": "colorbalance=rs=0.05:gs=0.02:bs=-0.04,eq=contrast=1.04:saturation=0.92",
    },
    "lightweight_fast": {
        "name": "Siêu Nhanh & Nhẹ Dung Lượng",
        "short": "CRF 23, preset superfast, đẩy nhanh nhiều tập cùng lúc.",
        "detail": "Giảm thời gian xuất video xuống mức tối thiểu và tạo tệp dung lượng gọn nhẹ để đồng bộ Drive và xuất bản gấp khi cần.",
        "specs": "H.264 | CRF 23 | Preset: superfast | Tối ưu tốc độ",
        "best_for": "Render gấp nhiều kỳ liên tiếp hoặc cần đẩy nhanh",
        "crf": 23,
        "preset": "superfast",
        "vf": "eq=contrast=1.03:saturation=1.05",
    },
}

SMART_COMBOS = {
    "audiostory_taynguyen": {
        "name": "AudioStory Tây Nguyên",
        "short": "Tây Nguyên 2.5D + Auto-Ducking Cồng Chiêng + Full HD Màu Ấm",
        "detail": "Bộ phối chuẩn nhất cho các tác phẩm về văn hóa Tây Nguyên: hạt sáng ấm 2.5D, cồng chiêng đầu/cuối, giọng đọc nổi bật trên nền bình ca.",
        "specs": "Remotion: tay_nguyen_25d | Audio: autoduck_gong | FFmpeg: hd_balanced_warm",
        "best_for": "Lệnh AUDIOSTORY, sách văn hóa Tây Nguyên & người bản địa",
        "remotion_style": "tay_nguyen_25d",
        "audio_mode": "autoduck_gong",
        "ffmpeg_preset": "hd_balanced_warm",
        "keywords": ["audiostory", "audiostrory", "tay nguyen", "k'ho", "kho", "koncauhe"],
    },
    "audiostory_book": {
        "name": "AudioStory Sách Dài Kỳ",
        "short": "Lật Trang Sách 3D + Giọng Phòng Thu Ấm + Full HD Màu Ấm",
        "detail": "Thiết kế riêng cho sách đọc nhiều kỳ: giao diện trang sách mở dễ theo dõi số kỳ/chương, giọng đọc ấm áp chống mỏi tai khi nghe dài.",
        "specs": "Remotion: book_page_3d | Audio: voice_warm_studio | FFmpeg: hd_balanced_warm",
        "best_for": "Sách đọc dài kỳ, hồi ký, tiểu thuyết nhiều chương",
        "remotion_style": "book_page_3d",
        "audio_mode": "voice_warm_studio",
        "ffmpeg_preset": "hd_balanced_warm",
        "keywords": ["sach", "chuong", "ky ", "tap ", "hoi ky"],
    },
    "yalyau_folk": {
        "name": "Yalyau Truyện Cổ K'Ho",
        "short": "Tranh Parallax 2.5D + Kể Chuyện SFX + Hoài Cổ Dịu Mắt",
        "detail": "Tạo chiều sâu tranh kể chuyện cổ tích Tây Nguyên kèm âm thanh thiên nhiên dịu nhẹ và tông màu giấy cổ trầm ấm.",
        "specs": "Remotion: folk_parallax | Audio: story_sfx_cinematic | FFmpeg: vintage_sepia_soft",
        "best_for": "Lệnh YALYAU, Truyện cổ K'Ho (Jơnau Yau K'Ho)",
        "remotion_style": "folk_parallax",
        "audio_mode": "story_sfx_cinematic",
        "ffmpeg_preset": "vintage_sepia_soft",
        "keywords": ["yalyau", "truyen co", "jonau yau", "dournes"],
    },
    "music_master": {
        "name": "Music Master / MV",
        "short": "Karaoke Phát Sáng + Âm Nhạc Hi-Fi Stereo + Lưu Trữ Master",
        "detail": "Tối đa hóa chất lượng âm thanh Stereo 256kbps và hình ảnh CRF 16 kèm lời chạy đồng bộ phát sáng nổi bật cho video ca nhạc.",
        "specs": "Remotion: karaoke_glow | Audio: music_hifi_master | FFmpeg: archival_master",
        "best_for": "Lệnh MUSIC MASTER, Ca khúc, Thánh ca, Dân ca",
        "remotion_style": "karaoke_glow",
        "audio_mode": "music_hifi_master",
        "ffmpeg_preset": "archival_master",
        "keywords": ["music", "nhac", "bai hat", "ca khuc", "thanh ca", "mv"],
    },
    "hanhhuong_sacred": {
        "name": "Hành Hương / Suy Niệm",
        "short": "Ánh Nến Tĩnh Lặng + Không Gian Vang Nhẹ + Màu Phim Điện Ảnh",
        "detail": "Bầu khí trang nghiêm với ánh nến vàng dịu, độ vang nhẹ sâu lắng và màu phim điện ảnh giàu chiều sâu.",
        "specs": "Remotion: sacred_candle | Audio: ambient_sacred | FFmpeg: cinema_film_grade",
        "best_for": "Lệnh HANHHUONG, Suy niệm, Linh đạo",
        "remotion_style": "sacred_candle",
        "audio_mode": "ambient_sacred",
        "ffmpeg_preset": "cinema_film_grade",
        "keywords": ["hanhhuong", "hanh huong", "suy niem", "kinh", "phung vu"],
    },
    "hocthuat_clean": {
        "name": "Học Thuật / Ngôn Ngữ",
        "short": "Điện Ảnh Tư Liệu + Thuần Giọng Sạch (Không BGM) + Full HD",
        "detail": "Ưu tiên tuyệt đối sự rõ ràng của giọng nói và ngữ âm K'Ho (tắt nhạc nền), kết hợp bố cục tư liệu gọn gàng dễ ghi chú.",
        "specs": "Remotion: cinema_doc | Audio: voice_pure_clean | FFmpeg: hd_balanced_warm",
        "best_for": "Lệnh HOCTHUAT, Từ điển, Nghiên cứu ngôn ngữ",
        "remotion_style": "cinema_doc",
        "audio_mode": "voice_pure_clean",
        "ffmpeg_preset": "hd_balanced_warm",
        "keywords": ["hocthuat", "hoc thuat", "nghien cuu", "tu dien", "ngu phap"],
    },
    "thuyetminh_news": {
        "name": "Thuyết Minh / Tin Tức",
        "short": "Hiện Đại Sắc Nét + Giọng Phòng Thu Ấm + Full HD Cân Bằng",
        "detail": "Giao diện thẻ kính mờ hiện đại, tiêu đề rõ mạch lạc và giọng thuyết minh chuẩn phát thanh.",
        "specs": "Remotion: modern_tech | Audio: voice_warm_studio | FFmpeg: hd_balanced_warm",
        "best_for": "Lệnh THUYETMINH, Bản tin, Giới thiệu dự án",
        "remotion_style": "modern_tech",
        "audio_mode": "voice_warm_studio",
        "ffmpeg_preset": "hd_balanced_warm",
        "keywords": ["thuyetminh", "thuyet minh", "tin tuc", "thong bao"],
    },
    "shorts_reels": {
        "name": "Shorts / Reels 9:16",
        "short": "Chữ Bật Nảy 9:16 + Auto-Ducking Cồng Chiêng + Rực Rỡ Nhanh",
        "detail": "Tối ưu thu hút người xem 3 giây đầu trên Facebook Reels và YouTube Shorts với chữ lớn bật nảy, màu tươi và tốc độ xuất nhanh.",
        "specs": "Remotion: shorts_punch | Audio: autoduck_gong | FFmpeg: shorts_fast_vivid",
        "best_for": "Mọi video dọc 9:16 cho Facebook Reels & YouTube Shorts",
        "remotion_style": "shorts_punch",
        "audio_mode": "autoduck_gong",
        "ffmpeg_preset": "shorts_fast_vivid",
        "keywords": ["shorts", "reels", "tiktok", "9x16", "9:16"],
    },
}

DEFAULT_PROFILE = {
    "engine": "remotion_combo",
    "gemini_options": [
        "gemini_auto_pipeline",
        "gemini_brand_intro_outro",
        "gemini_khomain_pronunciation",
        "gemini_ffmpeg_audio_clean",
        "gemini_dual_ratio_publish",
    ],
    "mode": "auto",
    "combo_id": "audiostory_taynguyen",
    "remotion_style": "tay_nguyen_25d",
    "audio_mode": "autoduck_gong",
    "ffmpeg_preset": "hd_balanced_warm",
    "apply_to_legacy": True,
}


def get_catalog():
    return {
        "counts": {
            "gemini_options": len(GEMINI_OPTIONS),
            "remotion": len(REMOTION_STYLES),
            "audio": len(AUDIO_MODES),
            "ffmpeg": len(FFMPEG_PRESETS),
            "combos": len(SMART_COMBOS),
            "total_combinations": len(REMOTION_STYLES) * len(AUDIO_MODES) * len(FFMPEG_PRESETS),
        },
        "gemini_options": GEMINI_OPTIONS,
        "remotion_styles": REMOTION_STYLES,
        "audio_modes": AUDIO_MODES,
        "ffmpeg_presets": FFMPEG_PRESETS,
        "smart_combos": SMART_COMBOS,
    }


def load_profile():
    if PROFILE_LOCAL.exists():
        try:
            data = json.loads(PROFILE_LOCAL.read_text(encoding="utf-8"))
            merged = dict(DEFAULT_PROFILE)
            merged.update(data)
            return merged
        except Exception:
            pass
    return dict(DEFAULT_PROFILE)


def select_media_fx(title="", command="", ratio="16:9", profile=None):
    prof = profile or load_profile()
    engine = prof.get("engine", "remotion_combo")
    if engine == "gemini":
        opts = [k for k in prof.get("gemini_options", []) if k in GEMINI_OPTIONS]
        return {
            "engine": "gemini",
            "gemini_options": opts,
            "gemini_details": {k: GEMINI_OPTIONS[k] for k in opts},
        }

    mode = prof.get("mode", "auto")
    if mode == "manual":
        r_id = prof.get("remotion_style", "tay_nguyen_25d")
        a_id = prof.get("audio_mode", "autoduck_gong")
        f_id = prof.get("ffmpeg_preset", "hd_balanced_warm")
        chosen_combo = "manual"
    elif mode == "combo" and prof.get("combo_id") in SMART_COMBOS:
        c = SMART_COMBOS[prof["combo_id"]]
        r_id, a_id, f_id = c["remotion_style"], c["audio_mode"], c["ffmpeg_preset"]
        chosen_combo = prof["combo_id"]
    else:
        hay = f"{command} {title} {ratio}".lower()
        chosen_combo = "audiostory_taynguyen"
        if "9:16" in hay or "9x16" in hay or "shorts" in hay or "reels" in hay:
            chosen_combo = "shorts_reels"
        else:
            for cid, c in SMART_COMBOS.items():
                if any(kw in hay for kw in c["keywords"]):
                    chosen_combo = cid
                    break
        c = SMART_COMBOS[chosen_combo]
        r_id, a_id, f_id = c["remotion_style"], c["audio_mode"], c["ffmpeg_preset"]

    if r_id not in REMOTION_STYLES:
        r_id = "tay_nguyen_25d"
    if a_id not in AUDIO_MODES:
        a_id = "autoduck_gong"
    if f_id not in FFMPEG_PRESETS:
        f_id = "hd_balanced_warm"

    return {
        "engine": "remotion_combo",
        "mode": mode,
        "combo_id": chosen_combo,
        "remotion_style": r_id,
        "audio_mode": a_id,
        "ffmpeg_preset": f_id,
        "remotion": REMOTION_STYLES[r_id],
        "audio": AUDIO_MODES[a_id],
        "ffmpeg": FFMPEG_PRESETS[f_id],
    }


def sync_profile_to_drive(profile):
    synced = []
    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaInMemoryUpload

        tok = Path(os.environ.get("KCH_TOKEN_DRIVE_SHEETS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "token_drive_sheets.json")))
        if not tok.exists():
            return {"ok": False, "error": "token_drive_sheets.json not found"}
        creds = Credentials.from_authorized_user_file(str(tok))
        service = build("drive", "v3", credentials=creds)
        payload = json.dumps(profile, ensure_ascii=False, indent=2).encode("utf-8")

        for folder_id in DRIVE_FOLDERS:
            q = f"name='MEDIA_FX_PROFILE.json' and '{folder_id}' in parents and trashed=false"
            res = service.files().list(q=q, fields="files(id,name)").execute().get("files", [])
            media = MediaInMemoryUpload(payload, mimetype="application/json", resumable=False)
            if res:
                service.files().update(fileId=res[0]["id"], media_body=media).execute()
                synced.append({"folder": folder_id, "action": "updated"})
            else:
                meta = {"name": "MEDIA_FX_PROFILE.json", "parents": [folder_id]}
                service.files().create(body=meta, media_body=media, fields="id").execute()
                synced.append({"folder": folder_id, "action": "created"})
        return {"ok": True, "synced": synced}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def save_profile(data):
    prof = load_profile()
    for k in ("engine", "gemini_options", "mode", "combo_id", "remotion_style", "audio_mode", "ffmpeg_preset", "apply_to_legacy"):
        if k in data:
            prof[k] = data[k]
    if prof.get("engine") == "remotion_combo" and prof.get("mode") == "combo" and prof.get("combo_id") in SMART_COMBOS:
        c = SMART_COMBOS[prof["combo_id"]]
        prof["remotion_style"] = c["remotion_style"]
        prof["audio_mode"] = c["audio_mode"]
        prof["ffmpeg_preset"] = c["ffmpeg_preset"]
    PROFILE_LOCAL.parent.mkdir(parents=True, exist_ok=True)
    PROFILE_LOCAL.write_text(json.dumps(prof, ensure_ascii=False, indent=2), encoding="utf-8")
    drive_res = sync_profile_to_drive(prof)
    return {"profile": prof, "resolved": select_media_fx(profile=prof), "drive_sync": drive_res}
