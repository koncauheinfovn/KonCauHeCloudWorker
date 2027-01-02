#!/usr/bin/env python3

KCH_AI_DISCLOSURE_LINE = "🤖 Minh bạch nguồn AI: Video có sử dụng công cụ AI hỗ trợ minh họa hình ảnh, giọng đọc và/hoặc hòa âm theo quy chuẩn KONCAUHE.INFO.VN."

def _kch_with_ai_disclosure(text):
    import re as _ai_re
    s = "" if text is None else str(text)
    paras = [p.strip() for p in _ai_re.split(r"\n\s*\n", s) if p.strip()]
    ai_pat = _ai_re.compile(
        r"(?i)(?:minh\s*bạch\s*(?:nguồn\s*)?ai|nhãn\s*công\s*bố\s*nội\s*dung\s*ai|công\s*bố\s*nội\s*dung\s*ai|containssyntheticmedia|ai\s*disclosure|công\s*cụ\s*ai\s*hỗ\s*trợ|hỗ\s*trợ\s*của\s*công\s*nghệ\s*ai)"
    )
    cleaned = []
    kept_ai = None
    for p in paras:
        if ai_pat.search(p):
            if kept_ai is None:
                kept_ai = p
            continue
        cleaned.append(p)
    ai_line = kept_ai or KCH_AI_DISCLOSURE_LINE
    if cleaned and all(tok.startswith("#") for tok in cleaned[-1].split()):
        cleaned.insert(-1, ai_line)
    else:
        cleaned.append(ai_line)
    return "\n\n".join(cleaned).strip()

import json
import os
import re
import unicodedata
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

CLOSING_BLESSING = (
    "Git kah tơngai, git kis sơnrài — Biết ý thức thời gian, biết sống với hoài niệm "
    "— Xin Đấng Emmanuel luôn ở cùng quý khán thính giả."
)

TARGET_KARAOKE_TITLE = "Karaoke Thánh Ca K'Ho — KONCAUHE"
MERGE_SOURCE_KEYS = {"karaoke thanh ca", "karaoke thanh ca k ho", "karaoke thanh ca k ho jongro yang", "jongro yang ca tung chua tap 3", "jong ro yang ca tung chua tap 3", "jongro yang ca tung chua tap 4", "jongro yang tap 3", "jongro yang tap 4"}

PLAYLIST_SPEC = {
    "Hòa Tấu Nhạc Cụ Tây Nguyên": {
        "aliases": [
            "hoa tau nhac cu tay nguyen",
            "hoa tau nhac cu tay nguyen khong loi koncauhe",
            "hoa tau nhac cu tay nguyen khong loi",
            "nhac khong loi hoa tau tay nguyen",
            "nhac khong loi koncauhe",
        ],
        "desc": (
            "Tuyển tập các bản Hòa Tấu Nhạc Cụ Tây Nguyên Không Lời độc bản (đàn T'rưng, sáo trúc, "
            "đàn đá, cồng chiêng, trống Hơgơr) giúp quý khán thính giả lắng đọng tâm hồn, tĩnh tâm và cầu nguyện mỗi ngày.\n\n"
            "Đăng ký kênh, bật chuông thông báo và theo dõi kho tư liệu tại https://koncauhe.info.vn\n\n"
            + CLOSING_BLESSING
            + "\n\n#NhacKhongLoi #HoaTauTayNguyen #NhacCuTayNguyen #KonCauHe #TayNguyen"
        ),
    },
    "Karaoke Thánh Ca K'Ho — KONCAUHE": {
        "aliases": [
            "jongro yang ca tung chua tap 3",
            "jong ro yang ca tung chua tap 3",
            "jongro yang tap 3",
            "jong ro yang 3",
        ],
        "desc": (
            "Tuyển tập Karaoke Thánh Ca K'Ho – Việt: JƠNGRƠ YÀNG – CA TỤNG CHÚA (Tập 3) "
            "do hệ thống KONCAUHE.INFO.VN biên tập và sản xuất trọn bộ.\n\n"
            "• Hòa âm mộc mạc, lời ca đối chiếu song ngữ K'Ho – Việt chuẩn chính tả và ngữ điệu phụng vụ.\n"
            "• Phục vụ ca đoàn, cộng đoàn giáo xứ và quý khán thính giả tập hát, cầu nguyện mỗi ngày.\n"
            "• Toàn bộ các bài hát thuộc Tập 3 được sắp xếp liên tục tại danh sách phát này.\n\n"
            "Đăng ký kênh, bật chuông thông báo và theo dõi kho tư liệu tại https://koncauhe.info.vn\n\n"
            + CLOSING_BLESSING
            + "\n\n#KonCauHe #KonCauHeInfoVn #JongRoYang #CaTungChua #KaraokeThanhCa #ThanhCaKHo #TayNguyen"
        ),
    },
    "Điều Cha Ông Không Thể Ngờ Tới (Phần I: Kiện Toàn Niềm Tin)": {
        "aliases": [
            "tieu thuyet dieu cha ong khong the ngo toi",
            "dieu cha ong khong the ngo toi",
            "dieu cha ong khong the ngo toi phan i kien toan niem tin",
            "kien toan niem tin",
        ],
        "desc": (
            "Sách nói trọn bộ tiểu thuyết văn hóa – lịch sử: Điều Cha Ông Không Thể Ngờ Tới "
            "(Phần I: Kiện Toàn Niềm Tin) phát hành chính thức trên KONCAUHE.INFO.VN.\n\n"
            "• Tái hiện chân thực đời sống tinh thần, ký ức đại ngàn và hành trình gặp gỡ đức tin của người K'Ho Tây Nguyên.\n"
            "• Giọng đọc truyền cảm kết hợp âm hưởng cồng chiêng và nhạc cụ truyền thống đặc sắc.\n"
            "• Tất cả các kỳ của tác phẩm được sắp xếp theo đúng mạch truyện để quý khán thính giả tiện theo dõi trọn bộ.\n\n"
            "Đăng ký kênh, bật chuông thông báo và đọc thêm tư liệu tại https://koncauhe.info.vn\n\n"
            + CLOSING_BLESSING
            + "\n\n#KonCauHe #KonCauHeInfoVn #DieuChaOngKhongTheNgoToi #KienToanNiemTin #SachNoi #VanHoaKHo #TayNguyen"
        ),
    },
    "Truyện Cổ K'Ho – Mạ – Srê (Jơnau Yau K'Ho)": {
        "aliases": [
            "truyen co huyen thoai",
            "truyen co va huyen thoai",
            "truyen co k ho ma sre",
            "truyen co k ho ma sre jonau yau k ho",
            "jonau yau k ho",
        ],
        "desc": (
            "Kho tàng Truyện Cổ K'Ho – Mạ – Srê (Jơnau Yau K'Ho) được sưu tầm, biên khảo từ di sản tư liệu "
            "của Jacques Dournes và Cha Cố Đa Minh Nguyễn Huy Trọng, chuyển thể sách nói tại KONCAUHE.INFO.VN.\n\n"
            "• Gìn giữ trọn vẹn huyền thoại lập địa, phong tục tập quán và trí tuệ dân gian đại ngàn.\n"
            "• Chuyển thể tôn trọng nguyên tác, gìn giữ chuẩn chính tả và ngữ âm K'Ho.\n"
            "• Tổng hợp đầy đủ các kỳ truyện cổ để quý khán thính giả thưởng thức liền mạch.\n\n"
            "Đăng ký kênh, bật chuông thông báo và khám phá thêm tại https://koncauhe.info.vn\n\n"
            + CLOSING_BLESSING
            + "\n\n#KonCauHe #KonCauHeInfoVn #TruyenCoKHo #JonauYauKHo #VanHoaTayNguyen #SachNoi"
        ),
    },
    "Chuyên Đề Văn Hóa & Thần Học Kòn Cau": {
        "aliases": [
            "van hoa nghien cuu",
            "van hoa va nghien cuu",
            "chuyen de van hoa than hoc kon cau",
            "chuyen de van hoa va than hoc kon cau",
        ],
        "desc": (
            "Loạt chuyên đề nghiên cứu chuyên sâu về Văn Hóa, Ngôn Ngữ, Dân Tộc Học và Thần Học hội nhập "
            "của cộng đồng K'Ho – Mạ – Srê tại KONCAUHE.INFO.VN.\n\n"
            "• Phân tích các biểu tượng văn hóa, luật tục, nghi lễ và đối thoại đức tin trên nền tảng học thuật vững chắc.\n"
            "• Tổng hợp đầy đủ các kỳ chuyên đề và tài liệu nghiên cứu phục vụ quý khán thính giả tìm hiểu chuyên sâu.\n\n"
            "Đăng ký kênh, bật chuông thông báo và tra cứu học liệu tại https://koncauhe.info.vn\n\n"
            + CLOSING_BLESSING
            + "\n\n#KonCauHe #KonCauHeInfoVn #VanHoaKHo #ThanHocHoiNhap #NghienCuuTayNguyen"
        ),
    },
    "Podcast & Bình Luận Văn Hóa Tây Nguyên": {
        "aliases": [
            "podcast binh luan",
            "podcast va binh luan",
            "podcast binh luan van hoa tay nguyen",
            "podcast va binh luan van hoa tay nguyen",
        ],
        "desc": (
            "Chuỗi Podcast & Bình Luận chuyên sâu về văn hóa, lịch sử, xã hội và đời sống tinh thần Tây Nguyên "
            "do KONCAUHE.INFO.VN thực hiện.\n\n"
            "• Những góc nhìn điềm đạm, sâu sắc và giàu tính đối thoại trước các vấn đề văn hóa – đức tin đương đại.\n"
            "• Toàn bộ các tập phát sóng được lưu trữ có hệ thống tại danh sách phát này.\n\n"
            "Đăng ký kênh, bật chuông thông báo và đồng hành cùng chúng tôi tại https://koncauhe.info.vn\n\n"
            + CLOSING_BLESSING
            + "\n\n#KonCauHe #KonCauHeInfoVn #PodcastTayNguyen #BinhLuanVanHoa #VanHoaKHo"
        ),
    },
}


def norm_key(text: str) -> str:
    s = unicodedata.normalize("NFD", str(text or ""))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = s.replace("đ", "d").replace("Đ", "D").lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def canonical_group_key(title: str) -> str:
    cur_key = norm_key(title)
    for canonical, spec in PLAYLIST_SPEC.items():
        ck = norm_key(canonical)
        alias_keys = {norm_key(a) for a in spec.get("aliases", [])}
        if cur_key == ck or cur_key in alias_keys:
            return ck
    return cur_key


def build_yt_client(token_raw: str):
    info = json.loads(token_raw)
    creds = Credentials.from_authorized_user_info(info)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def list_all_playlists(yt):
    items = []
    page_token = None
    while True:
        resp = yt.playlists().list(
            part="snippet,status,contentDetails",
            mine=True,
            maxResults=50,
            pageToken=page_token,
        ).execute()
        items.extend(resp.get("items", []))
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return items


def list_playlist_items(yt, playlist_id: str):
    items = []
    page_token = None
    while True:
        try:
            resp = yt.playlistItems().list(
                part="snippet,contentDetails",
                playlistId=playlist_id,
                maxResults=50,
                pageToken=page_token,
            ).execute()
        except Exception as _pl_err:
            if "playlistNotFound" in str(_pl_err) or "404" in str(_pl_err):
                break
            raise
        items.extend(resp.get("items", []))
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return items


def deduplicate_all_playlists(yt, label: str):
    playlists = list_all_playlists(yt)
    groups = {}
    for pl in playlists:
        title = pl.get("snippet", {}).get("title", "")
        gk = canonical_group_key(title)
        if not gk:
            continue
        groups.setdefault(gk, []).append(pl)

    total_merged_videos = 0
    total_deleted_playlists = 0

    for gk, group in groups.items():
        if len(group) < 2:
            continue

        group.sort(
            key=lambda p: (
                -int(p.get("contentDetails", {}).get("itemCount", 0) or 0),
                p.get("snippet", {}).get("publishedAt") or "9999-99-99T99:99:99Z",
                p["id"],
            )
        )
        main_pl = group[0]
        main_id = main_pl["id"]
        main_title = main_pl.get("snippet", {}).get("title", "")
        dups = group[1:]

        existing_vids = {
            it.get("contentDetails", {}).get("videoId")
            for it in list_playlist_items(yt, main_id)
            if it.get("contentDetails", {}).get("videoId")
        }

        group_merged = 0
        group_deleted = 0

        print(
            f"  [DEDUP GROUP] '{main_title}' | keep={main_id} "
            f"(items={len(existing_vids)}) | duplicates={len(dups)}"
        )

        for dup_pl in dups:
            dup_id = dup_pl["id"]
            dup_title = dup_pl.get("snippet", {}).get("title", "")
            dup_items = list_playlist_items(yt, dup_id)
            errors = 0

            for item in dup_items:
                vid = item.get("contentDetails", {}).get("videoId")
                item_id = item.get("id")
                if not vid:
                    continue
                if vid not in existing_vids:
                    try:
                        yt.playlistItems().insert(
                            part="snippet",
                            body={
                                "snippet": {
                                    "playlistId": main_id,
                                    "resourceId": {"kind": "youtube#video", "videoId": vid},
                                }
                            },
                        ).execute()
                        existing_vids.add(vid)
                        group_merged += 1
                        total_merged_videos += 1
                        print(f"    [MERGED] {vid}: '{dup_title}' ({dup_id}) -> '{main_title}' ({main_id})")
                    except HttpError as e:
                        status = getattr(getattr(e, "resp", None), "status", None)
                        if status in (400, 404):
                            print(f"    [SKIP INVALID] {vid} (HTTP {status}) in '{dup_title}': {e}")
                        else:
                            errors += 1
                            print(f"    [ERR] Failed inserting {vid} into {main_id}: {e}")
                            continue
                else:
                    print(f"    [ALREADY IN MAIN] {vid} in '{main_title}'")

                try:
                    yt.playlistItems().delete(id=item_id).execute()
                except HttpError as e:
                    status = getattr(getattr(e, "resp", None), "status", None)
                    if status in (400, 404):
                        print(f"    [SKIP DELETE ITEM] {item_id} (HTTP {status}) in '{dup_title}': {e}")
                    else:
                        errors += 1
                        print(f"    [ERR] Failed removing {item_id} from '{dup_title}': {e}")

            if errors == 0:
                try:
                    yt.playlists().delete(id=dup_id).execute()
                    group_deleted += 1
                    total_deleted_playlists += 1
                    print(f"    [DELETED DUP] '{dup_title}' ({dup_id})")
                except HttpError as e:
                    print(f"    [ERR] Could not delete duplicate playlist '{dup_title}' ({dup_id}): {e}")
            else:
                print(f"    [KEEP DUP] '{dup_title}' ({dup_id}) kept due to {errors} error(s)")

        print(
            f"  [DEDUP SUMMARY] {label} | kept='{main_title}' ({main_id}) | "
            f"merged_videos={group_merged} | deleted_duplicates={group_deleted}"
        )

    print(
        f"  [CHANNEL DEDUP TOTAL] {label} | "
        f"merged_videos={total_merged_videos} | deleted_duplicates={total_deleted_playlists}"
    )


def sync_channel(label: str, token_raw: str):
    print(f"=== Syncing {label} ===")
    yt = build_yt_client(token_raw)
    playlists = list_all_playlists(yt)
    by_key = {}
    for pl in playlists:
        title = pl.get("snippet", {}).get("title", "")
        k = norm_key(title)
        by_key.setdefault(k, []).append(pl)
        print(f"  [FOUND] {title} | id={pl['id']} | videos={pl.get('contentDetails', {}).get('itemCount', 0)}")

    # 1. Dam bao playlist dich JƠNGRƠ YÀNG – CA TỤNG CHÚA (Tập 3) ton tai
    target_pl = None
    target_keys = {norm_key(TARGET_KARAOKE_TITLE)} | set(PLAYLIST_SPEC[TARGET_KARAOKE_TITLE]["aliases"])
    for k in target_keys:
        if k in by_key:
            target_pl = by_key[k][0]
            break

    if target_pl is None:
        res = yt.playlists().insert(
            part="snippet,status",
            body={
                "snippet": {
                    "title": TARGET_KARAOKE_TITLE,
                    "description": _kch_with_ai_disclosure(PLAYLIST_SPEC[TARGET_KARAOKE_TITLE]["desc"]),
                },
                "status": {"privacyStatus": "public"},
            },
        ).execute()
        target_pl = res
        print(f"  [CREATED] {TARGET_KARAOKE_TITLE} ({target_pl['id']})")

    target_id = target_pl["id"]
    existing_vids = {
        it.get("contentDetails", {}).get("videoId")
        for it in list_playlist_items(yt, target_id)
        if it.get("contentDetails", {}).get("videoId")
    }

    # 2. Chuyen toan bo video tu "Karaoke Thanh Ca" sang JƠNGRƠ YÀNG (Tap 3) va xoa playlist thua
    for src_key in MERGE_SOURCE_KEYS:
        for src_pl in by_key.get(src_key, []):
            src_id = src_pl["id"]
            if src_id == target_id:
                continue
            src_title = src_pl.get("snippet", {}).get("title", "")
            src_items = list_playlist_items(yt, src_id)
            errors = 0
            for item in src_items:
                vid = item.get("contentDetails", {}).get("videoId")
                item_id = item.get("id")
                if not vid:
                    continue
                if vid not in existing_vids:
                    try:
                        yt.playlistItems().insert(
                            part="snippet",
                            body={
                                "snippet": {
                                    "playlistId": target_id,
                                    "resourceId": {"kind": "youtube#video", "videoId": vid},
                                }
                            },
                        ).execute()
                        existing_vids.add(vid)
                        print(f"  [MOVED] {vid}: '{src_title}' -> '{TARGET_KARAOKE_TITLE}'")
                    except HttpError as e:
                        errors += 1
                        print(f"  [ERR] Failed inserting {vid} into {target_id}: {e}")
                        continue
                else:
                    print(f"  [DEDUP] {vid} already in '{TARGET_KARAOKE_TITLE}'")
                try:
                    yt.playlistItems().delete(id=item_id).execute()
                except HttpError as e:
                    errors += 1
                    print(f"  [ERR] Failed removing {item_id} from '{src_title}': {e}")

            if errors == 0:
                try:
                    yt.playlists().delete(id=src_id).execute()
                    print(f"  [DELETED] Empty duplicate playlist '{src_title}' ({src_id})")
                except HttpError as e:
                    print(f"  [ERR] Could not delete playlist '{src_title}' ({src_id}): {e}")

    # 3. Nang cap tieu de + mo ta chuyen nghiep cho cac danh sach phat KONCAUHE (bo qua danh sach ngoai le)
    refreshed = list_all_playlists(yt)
    for pl in refreshed:
        pl_id = pl["id"]
        cur_title = pl.get("snippet", {}).get("title", "")
        cur_desc = pl.get("snippet", {}).get("description", "")
        cur_priv = pl.get("status", {}).get("privacyStatus", "public")
        cur_key = norm_key(cur_title)

        matched_canonical = None
        for canonical, spec in PLAYLIST_SPEC.items():
            if cur_key == norm_key(canonical) or cur_key in spec["aliases"]:
                matched_canonical = canonical
                break

        if not matched_canonical:
            print(f"  [SKIP] Untouched non-KONCAUHE playlist: {cur_title}")
            continue

        new_desc = PLAYLIST_SPEC[matched_canonical]["desc"]
        if cur_title == matched_canonical and cur_desc.strip() == new_desc.strip():
            print(f"  [OK] Already up to date: {matched_canonical}")
            continue

        yt.playlists().update(
            part="snippet,status",
            body={
                "id": pl_id,
                "snippet": {"title": matched_canonical, "description": _kch_with_ai_disclosure(new_desc)},
                "status": {"privacyStatus": cur_priv},
            },
        ).execute()
        print(f"  [UPDATED] '{cur_title}' -> '{matched_canonical}' ({pl_id})")

    # 4. Gop tong quat moi playlist trung ten / cung cuon sach thanh DUNG 1 playlist duy nhat
    deduplicate_all_playlists(yt, label)


def main():
    channels = [
        ("YouTube Channel 1 (YOUTUBE_TOKEN_JSON)", os.environ.get("YOUTUBE_TOKEN_JSON", "").strip()),
        ("YouTube Channel 2 (YOUTUBE_TOKEN_2_JSON)", os.environ.get("YOUTUBE_TOKEN_2_JSON", "").strip()),
    ]
    ran = 0
    for label, tok in channels:
        if not tok:
            print(f"[SKIP] {label} is empty.")
            continue
        sync_channel(label, tok)
        ran += 1
    assert ran > 0, "No YouTube token secret provided!"
    print(f"=== Completed playlist sync for {ran} channel(s) ===")


if __name__ == "__main__":
    main()
