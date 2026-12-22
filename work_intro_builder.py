#!/usr/bin/env python3
"""KONCAUHE — Loi gioi thieu & loi ket thuc tac pham rieng cho tung Muc dich (44 ma), giu nguyen Intro/Outro chung."""
import json
import os
import re

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(ROOT_DIR, "koncauhe_work_intro_config.json")

DEFAULT_WORK_INTRO = {
    "label": "Kỳ",
    "auto_number": True,
    "start_number": 1,
    "zero_pad": False,
    "audio_template": "Kính mời quý khán thính giả lắng nghe {label} {num}: {title}",
    "outro_template": "Quý khán thính giả vừa lắng nghe {label} {num}: {title}. Xin cảm ơn và hẹn gặp lại trong {label} {next_num}.",
}

PURPOSE_INTRO_DEFAULTS = {
    # Nhom 1: Ke chuyen, Van hoc & Cong dong
    "ST": {
        "label": "Kỳ",
        "audio_template": "Kính mời quý khán thính giả cùng bước vào không gian kể chuyện và lắng nghe {label} {num}: {title}",
        "outro_template": "Quý khán thính giả vừa lắng nghe trọn vẹn {label} {num}: {title}. Hẹn gặp lại quý vị ở {label} {next_num} tiếp theo."
    },
    "RD": {
        "label": "Chủ đề",
        "audio_template": "Mời quý khán thính giả cùng theo dõi câu chuyện thảo luận cộng đồng trong {label} {num}: {title}",
        "outro_template": "Đó là những góc nhìn nổi bật trong {label} {num}: {title}. Quý khán thính giả nghĩ sao? Hẹn gặp lại ở {label} {next_num}."
    },
    "CP": {
        "label": "Hồ sơ",
        "audio_template": "Quý khán thính giả đang đến với chuyên mục bí ẩn và kịch tính, {label} {num}: {title}",
        "outro_template": "Khép lại {label} {num}: {title}. Đừng bỏ lỡ những bí ẩn tiếp theo trong {label} {next_num}."
    },
    "BG": {
        "label": "Hồ sơ",
        "audio_template": "Mời quý khán thính giả cùng khám phá hành trình cuộc đời và dấu ấn trong {label} {num}: {title}",
        "outro_template": "Quý khán thính giả vừa theo dõi {label} {num}: {title}. Hẹn gặp lại trong hành trình nhân vật kế tiếp, {label} {next_num}."
    },
    "SR": {
        "label": "Số",
        "audio_template": "Chào mừng quý khán thính giả đến với bản tóm tắt và điểm nhấn cốt lõi, {label} {num}: {title}",
        "outro_template": "Vừa rồi là những ý chính chắt lọc từ {label} {num}: {title}. Hẹn gặp lại quý khán thính giả ở {label} {next_num}."
    },
    "CM": {
        "label": "Tập",
        "audio_template": "Mời quý khán thính giả cùng theo dõi diễn biến hấp dẫn của {label} {num}: {title}",
        "outro_template": "Tạm khép lại {label} {num}: {title}. Chờ đón diễn biến kế tiếp trong {label} {next_num} nhé."
    },
    "CT": {
        "label": "Tập",
        "audio_template": "Mời quý khán thính giả cùng bước vào cuộc hội thoại thú vị trong {label} {num}: {title}",
        "outro_template": "Cuộc trò chuyện {label} {num}: {title} xin tạm dừng tại đây. Hẹn gặp lại quý vị trong {label} {next_num}."
    },
    "FL": {
        "label": "Truyện số",
        "audio_template": "Kính mời quý khán thính giả lắng nghe kho tàng dân gian qua {label} {num}: {title}",
        "outro_template": "Quý khán thính giả vừa thưởng thức {label} {num}: {title}. Xin hẹn gặp lại trong câu chuyện dân gian {label} {next_num}."
    },
    "TH": {
        "label": "Bài",
        "audio_template": "Trân trọng kính mời quý khán thính giả cùng suy tư và tìm hiểu {label} {num}: {title}",
        "outro_template": "Xin cảm ơn quý khán thính giả đã cùng suy niệm qua {label} {num}: {title}. Kính hẹn gặp lại trong {label} {next_num}."
    },
    # Nhom 2: Mang xa hoi, Van hoa & Ca nhan hoa
    "VR": {
        "label": "Số",
        "audio_template": "Chào mừng quý khán thính giả đến với góc nhìn nổi bật hôm nay, {label} {num}: {title}",
        "outro_template": "Cảm ơn quý khán thính giả đã theo dõi {label} {num}: {title}. Hẹn gặp lại ở {label} {next_num} với nhiều góc nhìn mới."
    },
    "QT": {
        "label": "Thông điệp",
        "audio_template": "Mời quý khán thính giả cùng lắng đọng với {label} {num}: {title}",
        "outro_template": "Mong rằng {label} {num}: {title} sẽ mang đến nguồn cảm hứng an lành cho quý khán thính giả."
    },
    "NL": {
        "label": "Bản tin",
        "audio_template": "Kính gửi quý khán thính giả những điểm tin đáng chú ý trong {label} {num}: {title}",
        "outro_template": "Đó là toàn bộ nội dung {label} {num}: {title}. Kính chào và hẹn gặp lại quý vị trong {label} {next_num}."
    },
    "MM": {
        "label": "Số",
        "audio_template": "Cùng thư giãn với góc nhìn hài hước trong {label} {num}: {title}",
        "outro_template": "Chúc quý khán thính giả luôn vui vẻ sau {label} {num}: {title}. Hẹn gặp lại ở {label} {next_num}."
    },
    "SC": {
        "label": "Chuyên mục",
        "audio_template": "Mời quý khán thính giả cùng khám phá nét đẹp văn hóa trong {label} {num}: {title}",
        "outro_template": "Cảm ơn quý khán thính giả đã đồng hành cùng {label} {num}: {title}. Hẹn gặp lại trong {label} {next_num}."
    },
    "WR": {
        "label": "Bài viết",
        "audio_template": "Trân trọng giới thiệu tới quý khán thính giả {label} {num}: {title}",
        "outro_template": "Cảm ơn quý khán thính giả đã đón nghe {label} {num}: {title}. Hẹn gặp lại trong {label} {next_num}."
    },
    "EV": {
        "label": "Sự kiện",
        "audio_template": "Mời quý khán thính giả cùng điểm qua những khoảnh khắc đáng nhớ của {label} {num}: {title}",
        "outro_template": "Khép lại những dấu ấn của {label} {num}: {title}. Hẹn gặp lại quý vị ở {label} {next_num}."
    },
    "AS": {
        "label": "Kỳ",
        "audio_template": "Kính mời quý khán thính giả lắng nghe tác phẩm phát thanh {label} {num}: {title}",
        "outro_template": "Quý khán thính giả vừa lắng nghe {label} {num}: {title}. Kính hẹn gặp lại quý vị trong {label} {next_num}."
    },
    # Nhom 3: Am thanh, Phat thanh & Thu gian
    "PC": {
        "label": "Tập",
        "audio_template": "Chào mừng quý khán thính giả đến với chương trình Podcast, {label} {num}: {title}",
        "outro_template": "Cảm ơn quý khán thính giả đã trò chuyện cùng Podcast {label} {num}: {title}. Hẹn gặp lại trong {label} {next_num}."
    },
    "MV": {
        "label": "Ca khúc",
        "audio_template": "Mời quý khán thính giả cùng thưởng thức giai điệu trong {label} {num}: {title}",
        "outro_template": "Quý khán thính giả vừa thưởng thức {label} {num}: {title}. Chúc quý vị những phút giây thư thái."
    },
    "RL": {
        "label": "Phiên",
        "audio_template": "Mời quý khán thính giả thả lỏng tâm trí và thư giãn cùng {label} {num}: {title}",
        "outro_template": "Chúc quý khán thính giả thật nhiều bình an và năng lượng sau {label} {num}: {title}."
    },
    "AU": {
        "label": "Kỳ",
        "audio_template": "Kính mời quý khán thính giả đón nghe sách nói {label} {num}: {title}",
        "outro_template": "Khép lại trang sách nói {label} {num}: {title}. Hẹn gặp lại quý khán thính giả trong {label} {next_num}."
    },
    "NR": {
        "label": "Phần",
        "audio_template": "Mời quý khán thính giả cùng lắng nghe lời dẫn chuyện trong {label} {num}: {title}",
        "outro_template": "Cảm ơn quý khán thính giả đã lắng nghe {label} {num}: {title}. Hẹn gặp lại ở {label} {next_num}."
    },
    "MT": {
        "label": "Phiên",
        "audio_template": "Kính mời quý khán thính giả cùng tĩnh tâm và chiêm nghiệm trong {label} {num}: {title}",
        "outro_template": "Xin khép lại {label} {num}: {title} trong sự tĩnh lặng và bình an."
    },
    # Nhom 4: Giao duc, Khoa hoc, Lap trinh & Doi song
    "QZ": {
        "label": "Thử thách",
        "audio_template": "Quý khán thính giả đã sẵn sàng chưa? Cùng tham gia {label} {num}: {title}",
        "outro_template": "Quý khán thính giả đã trả lời đúng bao nhiêu câu trong {label} {num}: {title}? Hẹn gặp lại ở {label} {next_num}."
    },
    "FC": {
        "label": "Bộ thẻ",
        "audio_template": "Cùng ôn luyện nhanh và ghi nhớ hiệu quả qua {label} {num}: {title}",
        "outro_template": "Tuyệt vời! Quý khán thính giả vừa hoàn thành ôn tập {label} {num}: {title}. Tiếp tục với {label} {next_num} nhé."
    },
    "EX": {
        "label": "Bài",
        "audio_template": "Hôm nay, mời quý khán thính giả cùng tìm hiểu kiến thức cốt lõi trong {label} {num}: {title}",
        "outro_template": "Hy vọng {label} {num}: {title} đã giúp quý khán thính giả nắm rõ chủ đề này. Hẹn gặp lại trong {label} {next_num}."
    },
    "CD": {
        "label": "Bài học",
        "audio_template": "Chào mừng quý khán thính giả đến với hướng dẫn lập trình {label} {num}: {title}",
        "outro_template": "Chúc quý khán thính giả thực hành thành công {label} {num}: {title}. Hẹn gặp lại ở {label} {next_num}."
    },
    "MA": {
        "label": "Bài",
        "audio_template": "Mời quý khán thính giả cùng giải mã tư duy logic trong {label} {num}: {title}",
        "outro_template": "Cảm ơn quý khán thính giả đã cùng chinh phục {label} {num}: {title}. Hẹn gặp lại ở {label} {next_num}."
    },
    "KI": {
        "label": "Tập",
        "audio_template": "Chào mừng các bạn nhỏ và quý khán thính giả đến với {label} {num}: {title}",
        "outro_template": "Tạm biệt các bạn nhỏ và quý khán thính giả sau {label} {num}: {title}. Hẹn gặp lại ở {label} {next_num} nhé."
    },
    "SP": {
        "label": "Số",
        "audio_template": "Mời quý khán thính giả cùng theo dõi chuyên mục thể thao và rèn luyện, {label} {num}: {title}",
        "outro_template": "Chúc quý khán thính giả rèn luyện thật khỏe mạnh sau {label} {num}: {title}. Hẹn gặp lại ở {label} {next_num}."
    },
    "MD": {
        "label": "Số",
        "audio_template": "Mời quý khán thính giả cùng cập nhật kiến thức chăm sóc sức khỏe qua {label} {num}: {title}",
        "outro_template": "Chúc quý khán thính giả luôn dồi dào sức khỏe. Hẹn gặp lại trong {label} {next_num}."
    },
    # Nhom 5: Thuong mai, Du lieu, Van hanh & Ban dia hoa
    "AD": {
        "label": "Số",
        "audio_template": "Trân trọng giới thiệu tới quý khán thính giả điểm nổi bật trong {label} {num}: {title}",
        "outro_template": "Cảm ơn quý khán thính giả đã quan tâm theo dõi {label} {num}: {title}."
    },
    "RE": {
        "label": "Số",
        "audio_template": "Mời quý khán thính giả cùng đánh giá chi tiết và khách quan trong {label} {num}: {title}",
        "outro_template": "Đó là toàn bộ đánh giá cho {label} {num}: {title}. Hẹn gặp lại quý khán thính giả trong {label} {next_num}."
    },
    "SL": {
        "label": "Bài",
        "audio_template": "Trân trọng mời quý khán thính giả theo dõi phần trình bày {label} {num}: {title}",
        "outro_template": "Cảm ơn quý khán thính giả đã theo dõi phần trình bày {label} {num}: {title}."
    },
    "DV": {
        "label": "Bản cập nhật",
        "audio_template": "Mời quý khán thính giả cùng xem nhanh {label} {num}: {title}",
        "outro_template": "Cảm ơn quý vị đã cập nhật thông tin mới nhất trong {label} {num}: {title}."
    },
    "CH": {
        "label": "Biểu đồ",
        "audio_template": "Mời quý khán thính giả cùng phân tích dữ liệu trực quan qua {label} {num}: {title}",
        "outro_template": "Vừa rồi là những con số biết nói trong {label} {num}: {title}. Hẹn gặp lại ở {label} {next_num}."
    },
    "FN": {
        "label": "Số",
        "audio_template": "Chào mừng quý khán thính giả đến với bản tin tài chính {label} {num}: {title}",
        "outro_template": "Cảm ơn quý khán thính giả đã theo dõi bản tin {label} {num}: {title}. Hẹn gặp lại trong {label} {next_num}."
    },
    "TR": {
        "label": "Chặng",
        "audio_template": "Mời quý khán thính giả cùng khám phá hành trình trải nghiệm {label} {num}: {title}",
        "outro_template": "Khép lại {label} {num}: {title}. Hẹn gặp lại quý khán thính giả trên cung đường mới ở {label} {next_num}."
    },
    "RC": {
        "label": "Món số",
        "audio_template": "Hôm nay, mời quý khán thính giả cùng vào bếp thực hiện {label} {num}: {title}",
        "outro_template": "Chúc quý khán thính giả thực hiện thành công và ngon miệng với {label} {num}: {title}."
    },
    "JB": {
        "label": "Số",
        "audio_template": "Mời quý khán thính giả cùng tìm hiểu định hướng nghề nghiệp trong {label} {num}: {title}",
        "outro_template": "Chúc quý khán thính giả nhiều thành công trên hành trình sự nghiệp. Hẹn gặp lại ở {label} {next_num}."
    },
    "AV": {
        "label": "Tập",
        "audio_template": "Chào mừng quý khán thính giả đến với phần dẫn trực quan {label} {num}: {title}",
        "outro_template": "Cảm ơn quý khán thính giả đã đồng hành cùng {label} {num}: {title}. Hẹn gặp lại ở {label} {next_num}."
    },
    "LG": {
        "label": "Bài",
        "audio_template": "Mời quý khán thính giả cùng luyện tập ngôn ngữ qua {label} {num}: {title}",
        "outro_template": "Chúc quý khán thính giả luyện tập thật tốt với {label} {num}: {title}. Hẹn gặp lại ở {label} {next_num}."
    },
    "DB": {
        "label": "Báo cáo",
        "audio_template": "Kính gửi quý khán thính giả tổng quan số liệu trong {label} {num}: {title}",
        "outro_template": "Trên đây là tổng quan {label} {num}: {title}. Hẹn gặp lại quý vị trong {label} {next_num}."
    },
    "VS": {
        "label": "Số",
        "audio_template": "Mời quý khán thính giả cùng so sánh trực quan trong {label} {num}: {title}",
        "outro_template": "Đó là bức tranh đối chiếu của {label} {num}: {title}. Hẹn gặp lại quý khán thính giả ở {label} {next_num}."
    },
}


def sanitize_spoken_text(text: str) -> str:
    s = str(text or "").strip()
    s = re.sub(r"\bđộc\s+giả\b", "quý khán thính giả", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def get_purpose_default(purpose_code: str = "") -> dict:
    pcode = str(purpose_code or "").strip().upper()
    base = dict(DEFAULT_WORK_INTRO)
    if pcode and pcode in PURPOSE_INTRO_DEFAULTS:
        base.update(PURPOSE_INTRO_DEFAULTS[pcode])
    base["purpose_code"] = pcode or "ST"
    return base


def normalize_work_intro(raw=None, purpose_code: str = "") -> dict:
    src = raw if isinstance(raw, dict) else {}
    pcode = str(purpose_code or src.get("purpose_code") or "").strip().upper() or "ST"
    base = get_purpose_default(pcode)
    label = sanitize_spoken_text(src.get("label") or base["label"]) or base["label"]
    try:
        start_num = max(1, int(src.get("start_number", base["start_number"])))
    except Exception:
        start_num = 1
    zero_pad = bool(src.get("zero_pad", base["zero_pad"]))
    tpl = sanitize_spoken_text(src.get("audio_template") or base["audio_template"]) or base["audio_template"]
    otpl = sanitize_spoken_text(src.get("outro_template") or base["outro_template"]) or base["outro_template"]
    return {
        "purpose_code": pcode,
        "label": label,
        "auto_number": bool(src.get("auto_number", True)),
        "start_number": start_num,
        "zero_pad": zero_pad,
        "audio_template": tpl,
        "outro_template": otpl,
    }


def _load_store() -> dict:
    if not os.path.exists(CONFIG_PATH):
        return {"default": dict(DEFAULT_WORK_INTRO), "purposes": {}, "books": {}, "book_purposes": {}}
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return {"default": dict(DEFAULT_WORK_INTRO), "purposes": {}, "books": {}, "book_purposes": {}}
        data.setdefault("default", dict(DEFAULT_WORK_INTRO))
        data.setdefault("purposes", {})
        data.setdefault("books", {})
        data.setdefault("book_purposes", {})
        return data
    except Exception:
        return {"default": dict(DEFAULT_WORK_INTRO), "purposes": {}, "books": {}, "book_purposes": {}}


def _save_store(data: dict) -> None:
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG_PATH)


def save_work_intro_config(raw_cfg: dict, book_title: str = "", purpose_code: str = "") -> dict:
    pcode = str(purpose_code or (raw_cfg.get("purpose_code") if isinstance(raw_cfg, dict) else "") or "").strip().upper() or "ST"
    cfg = normalize_work_intro(raw_cfg, purpose_code=pcode)
    store = _load_store()
    store["purposes"][pcode] = cfg
    key = str(book_title or (raw_cfg.get("book_title") if isinstance(raw_cfg, dict) else "") or "").strip().lower()
    if key and key != "tác phẩm đang chọn":
        store["book_purposes"][f"{key}::{pcode}"] = cfg
        store["books"][key] = cfg
    _save_store(store)
    return cfg


def load_work_intro_config(book_title: str = "", purpose_code: str = "") -> dict:
    store = _load_store()
    pcode = str(purpose_code or "").strip().upper()
    key = str(book_title or "").strip().lower()

    if key and pcode and f"{key}::{pcode}" in store.get("book_purposes", {}):
        return normalize_work_intro(store["book_purposes"][f"{key}::{pcode}"], purpose_code=pcode)
    if pcode and pcode in store.get("purposes", {}):
        return normalize_work_intro(store["purposes"][pcode], purpose_code=pcode)
    if pcode:
        return get_purpose_default(pcode)
    if key and key in store.get("books", {}):
        return normalize_work_intro(store["books"][key])
    return normalize_work_intro(store.get("default"))


def format_episode_number(num: int, zero_pad: bool = False) -> str:
    n = max(1, int(num))
    return f"{n:02d}" if zero_pad else str(n)


def _fill_tpl(tpl: str, label: str, num_str: str, next_num_str: str, title: str) -> str:
    s = re.sub(r"\{label\}", label, tpl, flags=re.I)
    s = re.sub(r"\{num\}", num_str, s, flags=re.I)
    s = re.sub(r"\{next_num\}", next_num_str, s, flags=re.I)
    s = re.sub(r"\{title\}", title, s, flags=re.I)
    return sanitize_spoken_text(s)


def build_work_intro_script(
    book_title: str,
    episode_num=None,
    work_intro=None,
    include_author_intro: bool = False,
    author_name: str = "",
    purpose_code: str = "",
) -> dict:
    title = sanitize_spoken_text(book_title) or "Tác phẩm"
    pcode = str(purpose_code or (work_intro.get("purpose_code") if isinstance(work_intro, dict) else "") or "").strip().upper()
    cfg = normalize_work_intro(work_intro, purpose_code=pcode) if isinstance(work_intro, dict) else load_work_intro_config(title, purpose_code=pcode)
    num = cfg["start_number"] if episode_num is None else max(1, int(episode_num))
    num_str = format_episode_number(num, cfg["zero_pad"])
    next_num_str = format_episode_number(num + 1, cfg["zero_pad"])
    episode_tag = f"{cfg['label']} {num_str}".strip()

    tts_intro = _fill_tpl(cfg["audio_template"], cfg["label"], num_str, next_num_str, title)
    tts_outro = _fill_tpl(cfg["outro_template"], cfg["label"], num_str, next_num_str, title)

    if include_author_intro and str(author_name or "").strip():
        au = sanitize_spoken_text(author_name)
        if au.lower() not in tts_intro.lower():
            tts_intro = f"{tts_intro.rstrip('.')}. Tác giả: {au}."

    return {
        "purpose_code": cfg["purpose_code"],
        "config": cfg,
        "book_title": title,
        "episode_number": num,
        "episode_number_str": num_str,
        "episode_tag": episode_tag,
        "title_prefix": f"{episode_tag} — ",
        "tts_intro_text": tts_intro,
        "tts_outro_text": tts_outro,
        "shared_intro_outro_unchanged": True,
    }


def list_purpose_defaults() -> dict:
    return {k: get_purpose_default(k) for k in PURPOSE_INTRO_DEFAULTS}
