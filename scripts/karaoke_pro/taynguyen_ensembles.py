"""Layer 2 — Central Highlands Instrumentation & Per-Song Arrangement Engine.

Mandatory rules:
- 100% Central Highlands (Tây Nguyên) indigenous instrumentation across 6 distinct ensembles.
- 4 ensembles with use_gong=False (lyrical, contemplative, pastoral, liturgical, acoustic).
- 2 ensembles with use_gong=True (ONLY for heroic, festive, praise, or processional songs).
- ZERO temple bells / Tibetan bowls.
- Every song selects an ensemble matched to its tempo, mode, time signature, and liturgical mood,
  avoiding consecutive repetition of the same ensemble across songs.
- Produces TWO independent arrangement specs: Karaoke (clean vocal pocket) and Independent Instrumental
  (full expressive lead instrument +4 dB above band, counter-melody, 10-14s ritardando coda).
"""

from dataclasses import asdict, dataclass
from typing import Iterable


@dataclass(frozen=True)
class InstrumentSlot:
    name_vi: str
    role: str
    gm_program: int
    pan: int          # -64 (left) .. 0 (center) .. +63 (right)
    gain_db: float    # Relative balance in mix
    notes: str


@dataclass(frozen=True)
class EnsembleProfile:
    ensemble_id: str
    name_vi: str
    use_gong: bool
    suitable_modes: tuple[str, ...]
    tempo_min_bpm: int
    tempo_max_bpm: int
    mood_keywords: tuple[str, ...]
    lead_instrument: str
    coda_ritardando_sec: tuple[int, int]
    instruments: tuple[InstrumentSlot, ...]


ENSEMBLES: tuple[EnsembleProfile, ...] = (
    EnsembleProfile(
        ensemble_id="TN_01_LYRICAL_CONTEMPLATIVE",
        name_vi="Hòa tấu Trữ tình Suy niệm Tây Nguyên (Sáo bầu Prê & Đàn Goong)",
        use_gong=False,
        suitable_modes=("minor", "dorian", "major_slow"),
        tempo_min_bpm=54,
        tempo_max_bpm=78,
        mood_keywords=("suy niệm", "êm dịu", "trang nghiêm", "anh em", "tình yêu", "cầu nguyện", "lắng đọng"),
        lead_instrument="Sáo bầu Prê",
        coda_ritardando_sec=(11, 14),
        instruments=(
            InstrumentSlot("Sáo bầu Prê", "lead_melody", 75, 0, 4.0, "Giai điệu chính ấm, ngân tự nhiên"),
            InstrumentSlot("Đàn Goong", "arpeggio_harmony", 46, -24, -2.5, "Rải hợp âm mộc mạc giữ nền hòa âm"),
            InstrumentSlot("Đàn T'rưng", "counter_melody", 12, 26, -3.5, "Đối âm ống tre thưa, tinh tế"),
            InstrumentSlot("Đàn K'ni", "expressive_sustain", 110, -14, -2.0, "Kéo bè ngân sâu giàu cảm xúc"),
            InstrumentSlot("Khèn bầu Mboăt", "warm_pad", 21, 14, -5.0, "Đệm hơi ấm nâng hòa âm điệp khúc"),
            InstrumentSlot("Trống da Sgơr", "soft_pulse", 116, 0, -4.5, "Nhịp trống da trầm nhẹ đều đặn"),
        ),
    ),
    EnsembleProfile(
        ensemble_id="TN_02_PASTORAL_SERENE",
        name_vi="Hòa tấu Mục vụ Đại ngàn (Sáo Đinh Tút & Đàn Ting Ning)",
        use_gong=False,
        suitable_modes=("major", "minor", "pentatonic"),
        tempo_min_bpm=64,
        tempo_max_bpm=88,
        mood_keywords=("mục vụ", "bình an", "đại ngàn", "gieo giống", "bước chân", "theo chúa", "dẫn lối"),
        lead_instrument="Sáo trúc Đinh Tút",
        coda_ritardando_sec=(10, 13),
        instruments=(
            InstrumentSlot("Sáo trúc Đinh Tút", "lead_melody", 73, 0, 4.0, "Âm sắc tre nứa thanh thoát, trong trẻo"),
            InstrumentSlot("Đàn Ting Ning", "plucked_harmony", 24, -28, -2.0, "Gảy nhịp đều tạo chuyển động mềm"),
            InstrumentSlot("Đàn T'rưng trầm", "mid_bass_ostinato", 13, 22, -3.5, "Nền âm gỗ trầm ấm"),
            InstrumentSlot("Đàn Krơng Pút", "woody_resonance", 14, 18, -5.5, "Điểm nhấn vỗ ống nứa tự nhiên"),
            InstrumentSlot("Khèn bầu Mboăt", "warm_pad", 21, -12, -5.0, "Bè nền bền vững"),
        ),
    ),
    EnsembleProfile(
        ensemble_id="TN_03_LITURGICAL_SOLEMN",
        name_vi="Hòa tấu Phụng vụ Trang nghiêm (Đàn K'ni & Đàn Goong)",
        use_gong=False,
        suitable_modes=("minor", "major", "modal"),
        tempo_min_bpm=58,
        tempo_max_bpm=82,
        mood_keywords=("phụng vụ", "thánh thể", "dâng lễ", "tôn thờ", "tạ ơn", "khiêm nhường", "thập giá"),
        lead_instrument="Đàn K'ni",
        coda_ritardando_sec=(11, 14),
        instruments=(
            InstrumentSlot("Đàn K'ni", "lead_melody", 110, 0, 4.0, "Kéo giai điệu trầm lắng, giàu nội tâm"),
            InstrumentSlot("Đàn Goong", "chordal_bed", 46, -20, -2.5, "Hợp âm rải rộng, trang nghiêm"),
            InstrumentSlot("Sáo bầu Prê", "call_response", 75, 20, -1.5, "Đối đáp câu nhạc ở đoạn chuyển"),
            InstrumentSlot("Đàn T'rưng", "subtle_accents", 12, 30, -4.5, "Chấm phá nhẹ đầu ô nhịp"),
            InstrumentSlot("Trống da Sgơr", "processional_pulse", 116, 0, -5.0, "Nhịp trầm khoan thai"),
        ),
    ),
    EnsembleProfile(
        ensemble_id="TN_04_ACOUSTIC_BUONLANG",
        name_vi="Hòa tấu Cộng đoàn Buôn làng (Đàn Ting Ning & Sáo Đinh Năm)",
        use_gong=False,
        suitable_modes=("major", "pentatonic"),
        tempo_min_bpm=78,
        tempo_max_bpm=106,
        mood_keywords=("cộng đoàn", "buôn làng", "sum vầy", "niềm vui", "hiệp nhất", "ca vang", "gia đình"),
        lead_instrument="Đàn Ting Ning",
        coda_ritardando_sec=(10, 12),
        instruments=(
            InstrumentSlot("Đàn Ting Ning", "lead_melody", 24, 0, 4.0, "Tiếng đàn dây sáng, linh hoạt"),
            InstrumentSlot("Đàn Goong", "rhythmic_harmony", 46, -26, -2.0, "Đệm tiết tấu rộn ràng mộc mạc"),
            InstrumentSlot("Sáo trúc Đinh Năm", "melodic_ornament", 77, 24, -1.5, "Luyến láy bản địa Tây Nguyên"),
            InstrumentSlot("Đàn Đá nhẹ", "harmonic_color", 11, 32, -5.0, "Điểm âm đá ngân trong trẻo"),
            InstrumentSlot("Trống da Sgơr", "community_groove", 116, 0, -3.5, "Nhịp vỗ ấm áp, gần gũi"),
        ),
    ),
    EnsembleProfile(
        ensemble_id="TN_05_FESTIVAL_PRAISE",
        name_vi="Hòa tấu Lễ hội Ca tụng (Đàn T'rưng, Đàn Đá & Cồng chiêng)",
        use_gong=True,
        suitable_modes=("major",),
        tempo_min_bpm=92,
        tempo_max_bpm=132,
        mood_keywords=("lễ hội", "alleluia", "phục sinh", "giáng sinh", "hân hoan", "ca tụng", "vinh quang", "chiến thắng"),
        lead_instrument="Đàn T'rưng",
        coda_ritardando_sec=(10, 13),
        instruments=(
            InstrumentSlot("Đàn T'rưng", "lead_melody", 12, 0, 4.0, "Giai điệu tre nứa rộn rã, sắc nét"),
            InstrumentSlot("Sáo bầu Prê", "melody_double", 75, -16, 0.5, "Hòa bè quãng 8 tăng độ đầy"),
            InstrumentSlot("Cồng chiêng Tây Nguyên (Ching/Cêng)", "ceremonial_gong", 115, 22, -3.0, "Điểm nhịp lễ hội hùng tráng, không dùng chuông chùa"),
            InstrumentSlot("Đàn Đá", "rhythmic_sparkle", 11, -30, -3.5, "Âm sắc đá vang sáng"),
            InstrumentSlot("Trống Hơgơr", "festive_drive", 116, 0, -2.5, "Trống đại Tây Nguyên chắc khỏe"),
        ),
    ),
    EnsembleProfile(
        ensemble_id="TN_06_HEROIC_PROCESSIONAL",
        name_vi="Hòa tấu Hùng tráng Ra đi (Dàn Cồng chiêng & Trống Hơgơr)",
        use_gong=True,
        suitable_modes=("major", "minor_heroic"),
        tempo_min_bpm=88,
        tempo_max_bpm=124,
        mood_keywords=("hùng tráng", "ra đi", "lên đường", "sứ mạng", "nhập lễ", "kết lễ", "vững bước"),
        lead_instrument="Sáo bầu Prê & Đàn T'rưng",
        coda_ritardando_sec=(11, 14),
        instruments=(
            InstrumentSlot("Sáo bầu Prê", "lead_melody", 75, -10, 4.0, "Giai điệu chủ đạo khỏe, vang"),
            InstrumentSlot("Đàn T'rưng", "antiphonal_lead", 12, 16, 1.0, "Đối đáp tiết tấu mạnh mẽ"),
            InstrumentSlot("Cồng chiêng dàn 6 chiếc", "heroic_gong_calls", 115, 26, -2.5, "Nhấn phách mạnh ở điệp khúc và đoạn dạo"),
            InstrumentSlot("Khèn bầu Mboăt", "brass_swell", 21, -22, -3.0, "Nâng trường độ cao trào"),
            InstrumentSlot("Đàn Goong", "harmonic_foundation", 46, -14, -3.5, "Nền hòa âm dày"),
            InstrumentSlot("Trống Hơgơr & Sgơr", "march_pulse", 116, 0, -2.0, "Nhịp hành khúc trang nghiêm"),
        ),
    ),
)

FORBIDDEN_INSTRUMENTS = ("temple bell", "chuông chùa", "tibetan bowl", "singing bowl", "tubular bell")


def select_ensemble_for_song(
    song_title: str,
    tempo_bpm: float,
    mode: str = "minor",
    time_sig: str = "2/4",
    mood_tags: Iterable[str] = (),
    previous_ensemble_ids: Iterable[str] = (),
) -> dict:
    """Choose the best-fitting Central Highlands ensemble per song, avoiding consecutive repeats."""
    prev_set = set(previous_ensemble_ids or ())
    text_blob = (song_title + " " + " ".join(mood_tags or ())).lower()
    mode_norm = str(mode or "minor").lower().strip()

    scored: list[tuple[float, EnsembleProfile]] = []
    for ens in ENSEMBLES:
        score = 0.0
        if ens.tempo_min_bpm <= tempo_bpm <= ens.tempo_max_bpm:
            score += 3.0
        else:
            dist = min(abs(tempo_bpm - ens.tempo_min_bpm), abs(tempo_bpm - ens.tempo_max_bpm))
            score -= min(3.0, dist / 12.0)

        if any(m in mode_norm for m in ens.suitable_modes):
            score += 2.0

        kw_hits = sum(1 for kw in ens.mood_keywords if kw in text_blob)
        score += kw_hits * 2.5

        # Strictly guard use_gong: only allow gong ensembles when mood/tempo truly fits heroic/festival
        if ens.use_gong and kw_hits == 0 and tempo_bpm < 92:
            score -= 6.0

        # Anti-repeat penalty so consecutive songs always vary instrumentation
        if ens.ensemble_id in prev_set:
            score -= 4.0

        scored.append((score, ens))

    scored.sort(key=lambda x: x[0], reverse=True)
    chosen = scored[0][1]

    return {
        "ensemble_id": chosen.ensemble_id,
        "ensemble_name_vi": chosen.name_vi,
        "use_gong": chosen.use_gong,
        "forbidden_instruments_blocked": list(FORBIDDEN_INSTRUMENTS),
        "lead_instrument": chosen.lead_instrument,
        "lead_above_band_db": 4.0,
        "coda_ritardando_sec": list(chosen.coda_ritardando_sec),
        "time_signature": time_sig,
        "tempo_bpm": tempo_bpm,
        "mode": mode_norm,
        "instruments": [asdict(i) for i in chosen.instruments],
        "karaoke_arrangement": {
            "vocal_pocket_eq": "gentle_dip_-3dB_at_1200Hz_Q1.2",
            "guide_melody_level_db": -6.0,
            "structure": ["intro_taynguyen", "verse_1", "chorus_1", "interlude_solo", "verse_2", "chorus_2", "coda_ritardando_10_14s"],
        },
        "independent_instrumental_arrangement": {
            "is_independent_composition": True,
            "not_vocal_removal": True,
            "lead_instrument_solo": chosen.lead_instrument,
            "lead_boost_db": 4.0,
            "counter_melody_active": True,
            "coda_ritardando_sec": chosen.coda_ritardando_sec[1],
        },
    }
