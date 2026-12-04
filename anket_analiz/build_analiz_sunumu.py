#!/usr/bin/env python3
"""
Yapay Zekâ Destekli Postür Ergonomisi Asistanı — Analiz Fazı Sunumu Üreticisi (.pptx).

Planlama Fazı sunumunun kurumsal kimliğiyle (ESOGÜ logosu, lacivert/teal/amber palet,
Times New Roman tipografi, 16:9 geniş ekran) birebir uyumlu 14 slaytlık Analiz Fazı sunumunu
summary_metrics.json ve güncel grafiklerden dinamik olarak üretir.

Yeni anket yanıtları geldiğinde update_all.py çalıştırılarak tüm sayısal göstergeler ve
grafikler tek komutla sunuma yansıtılır.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

# Planlama Fazı sunumuyla birebir renk paleti
C_NAVY = RGBColor(0x11, 0x1A, 0x2E)
C_SLATE = RGBColor(0x14, 0x21, 0x3D)
C_TEAL = RGBColor(0x0D, 0x7C, 0x70)
C_TEAL_LIGHT = RGBColor(0xE3, 0xF1, 0xEF)
C_AMBER = RGBColor(0xE8, 0x92, 0x0C)
C_GOLD = RGBColor(0xFA, 0xD4, 0x8B)
C_RED = RGBColor(0xC5, 0x30, 0x30)
C_RED_BG = RGBColor(0xFD, 0xED, 0xED)
C_BG = RGBColor(0xF5, 0xF7, 0xF8)
C_CARD = RGBColor(0xFC, 0xFD, 0xFD)
C_BORDER = RGBColor(0xDC, 0xE4, 0xEA)
C_BODY = RGBColor(0x4A, 0x55, 0x68)
C_MUTED = RGBColor(0xBF, 0xCC, 0xDA)
C_WHITE = RGBColor(0xFF, 0xFF, 0xFF)

FONT_FAMILY = "Times New Roman"


def _set_bg(slide, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _add_textbox(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    text: str,
    size: float = 14,
    bold: bool = False,
    italic: bool = False,
    color: RGBColor = C_BODY,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.04)
    tf.margin_right = Inches(0.04)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = align
    r = p.add_run()
    r.text = text
    r.font.name = FONT_FAMILY
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.italic = italic
    r.font.color.rgb = color
    return tb


def _add_rect(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    fill_color: RGBColor,
    line_color: RGBColor | None = None,
    line_pt: float = 1.0,
    rounded: bool = True,
):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    sh = slide.shapes.add_shape(shape_type, Inches(left), Inches(top), Inches(width), Inches(height))
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill_color
    if line_color is not None:
        sh.line.color.rgb = line_color
        sh.line.width = Pt(line_pt)
    else:
        sh.line.fill.background()
    if rounded and len(sh.adjustments) > 0:
        sh.adjustments[0] = 0.05
    return sh


def _add_header(slide, kicker: str, title: str, slide_num: int, total_slides: int) -> None:
    _set_bg(slide, C_BG)
    _add_textbox(slide, 0.75, 0.42, 10.8, 0.28, kicker, size=11.5, bold=True, color=C_TEAL)
    _add_textbox(slide, 0.75, 0.72, 11.8, 0.56, title, size=29, bold=True, color=C_SLATE)
    # Alt ince ayırıcı çizgi ve sayfa numarası
    _add_rect(slide, 0.75, 7.05, 11.83, 0.015, C_BORDER, rounded=False)
    _add_textbox(
        slide,
        0.75,
        7.10,
        9.0,
        0.28,
        "ESOGÜ Bilgisayar Mühendisliği · 152116025 Tasarım Süreçleri · Analiz Fazı",
        size=10,
        color=C_BODY,
    )
    _add_textbox(
        slide,
        11.4,
        7.10,
        1.18,
        0.28,
        f"{slide_num} / {total_slides}",
        size=10,
        bold=True,
        color=C_TEAL,
        align=PP_ALIGN.RIGHT,
    )


def _add_insight_card(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    title: str,
    body: str,
    accent: RGBColor = C_TEAL,
) -> None:
    _add_rect(slide, left, top, width, height, C_CARD, line_color=C_BORDER, line_pt=0.8)
    _add_rect(slide, left, top, 0.07, height, accent, rounded=False)
    _add_textbox(slide, left + 0.18, top + 0.10, width - 0.28, 0.30, title, size=13.5, bold=True, color=C_SLATE)
    _add_textbox(slide, left + 0.18, top + 0.42, width - 0.28, height - 0.50, body, size=12, color=C_BODY)


def _add_kpi_card(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    value: str,
    label: str,
    sub: str,
    accent: RGBColor = C_TEAL,
) -> None:
    _add_rect(slide, left, top, width, height, C_CARD, line_color=C_BORDER, line_pt=0.9)
    _add_rect(slide, left, top, width, 0.07, accent, rounded=False)
    _add_textbox(slide, left + 0.18, top + 0.20, width - 0.36, 0.62, value, size=34, bold=True, color=accent)
    _add_textbox(slide, left + 0.18, top + 0.86, width - 0.36, 0.32, label, size=14, bold=True, color=C_SLATE)
    _add_textbox(slide, left + 0.18, top + 1.18, width - 0.36, height - 1.28, sub, size=11.5, color=C_BODY)


def _add_table(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    col_widths: Sequence[float],
    font_size: float = 11.5,
) -> None:
    n_rows = len(rows) + 1
    n_cols = len(headers)
    tbl_shape = slide.shapes.add_table(n_rows, n_cols, Inches(left), Inches(top), Inches(width), Inches(height))
    table = tbl_shape.table
    for i, w in enumerate(col_widths):
        table.columns[i].width = Inches(w)

    # Başlık satırı
    for c_idx, h_text in enumerate(headers):
        cell = table.cell(0, c_idx)
        cell.fill.solid()
        cell.fill.fore_color.rgb = C_NAVY
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT
        r = p.add_run()
        r.text = h_text
        r.font.name = FONT_FAMILY
        r.font.size = Pt(font_size + 0.5)
        r.font.bold = True
        r.font.color.rgb = C_WHITE

    # Veri satırları
    for r_idx, row in enumerate(rows, start=1):
        bg = C_CARD if r_idx % 2 == 1 else C_TEAL_LIGHT
        for c_idx, val in enumerate(row):
            cell = table.cell(r_idx, c_idx)
            cell.fill.solid()
            cell.fill.fore_color.rgb = bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT
            r = p.add_run()
            r.text = val
            r.font.name = FONT_FAMILY
            r.font.size = Pt(font_size)
            r.font.bold = c_idx == 0
            r.font.color.rgb = C_TEAL if c_idx == 0 else C_SLATE


def _add_picture_fit(slide, img_path: Path, left: float, top: float, max_w: float, max_h: float) -> None:
    from PIL import Image

    with Image.open(img_path) as im:
        iw, ih = im.size
    ratio = min(max_w / iw, max_h / ih)
    w = iw * ratio
    h = ih * ratio
    x = left + (max_w - w) / 2
    y = top + (max_h - h) / 2
    slide.shapes.add_picture(str(img_path), Inches(x), Inches(y), width=Inches(w), height=Inches(h))


def build_presentation(metrics_path: Path, charts_dir: Path, logo_path: Path, output_path: Path) -> Path:
    m: Dict[str, Any] = json.loads(metrics_path.read_text(encoding="utf-8"))
    lk = m["likert"]
    n_total = m["n_total"]
    total_slides = 14

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # ------------------------------------------------------------------
    # SLIDE 1 — KAPAK
    # ------------------------------------------------------------------
    s1 = prs.slides.add_slide(blank)
    _set_bg(s1, C_NAVY)
    if logo_path.exists():
        s1.shapes.add_picture(str(logo_path), Inches(0.88), Inches(0.82), width=Inches(0.98), height=Inches(0.98))
    _add_textbox(s1, 2.08, 1.18, 7.5, 0.30, "TASARIM SÜREÇLERİ DERSİ • ANALİZ FAZI", size=12.5, bold=True, color=C_AMBER)
    _add_textbox(
        s1,
        0.88,
        2.25,
        11.6,
        1.85,
        "Yapay Zekâ Destekli\nPostür Ergonomisi Asistanı",
        size=52,
        bold=True,
        color=C_BG,
    )
    _add_textbox(
        s1,
        0.88,
        4.25,
        10.2,
        0.72,
        f"Kullanıcı Anketi Bulguları (N = {n_total}), Veri Akış Diyagramları (DFD)\nve Yazılım Gereksinim Belirtimi (SRS)",
        size=18,
        color=C_MUTED,
    )
    _add_rect(s1, 0.88, 5.20, 0.72, 0.05, C_AMBER, rounded=False)
    _add_textbox(
        s1,
        0.88,
        5.96,
        7.2,
        0.30,
        "Görkem GÖKSEL (Grup Koordinatörü) · Oğuzhan KIR · Arda Erdoğan DURAN",
        size=12,
        color=C_MUTED,
    )
    _add_textbox(s1, 0.88, 6.26, 5.2, 0.30, "Kaan Deniz YÜRÜK · Uğurcan KAYA", size=12, color=C_MUTED)
    _add_textbox(
        s1,
        8.60,
        5.96,
        3.85,
        0.30,
        "Danışman: Dr. Yıldıray ANAGÜN",
        size=12,
        color=C_MUTED,
        align=PP_ALIGN.RIGHT,
    )
    _add_textbox(
        s1,
        8.10,
        6.26,
        4.35,
        0.30,
        "ESOGÜ Bilgisayar Mühendisliği · Aralık 2026",
        size=12,
        color=C_MUTED,
        align=PP_ALIGN.RIGHT,
    )

    # ------------------------------------------------------------------
    # SLIDE 2 — B.1 · ANALİZ YÖNTEMİ VE PİLOT ÖZET
    # ------------------------------------------------------------------
    s2 = prs.slides.add_slide(blank)
    _add_header(s2, "B.1 · BİLGİ TOPLAMA YÖNTEMLERİ VE ÖZET", "Analiz yaklaşımı ve anket bulgularına genel bakış", 2, total_slides)

    # 4 KPI kartı üst sıra
    _add_kpi_card(
        s2,
        0.75,
        1.52,
        2.78,
        1.88,
        f"N = {n_total}",
        "Pilot Anket Katılımı",
        f"16 soruluk Google Forms; veri toplama sürdükçe Python boru hattı ile güncellenir.",
        accent=C_NAVY,
    )
    _add_kpi_card(
        s2,
        3.77,
        1.52,
        2.78,
        1.88,
        f"%{m['any_pain_pct']:.1f}",
        "Ağrı Yaygınlığı",
        "Son 3 ayda boyun, omuz veya bel bölgesinde en az bir kez ağrı yaşayanlar.",
        accent=C_RED,
    )
    _add_kpi_card(
        s2,
        6.79,
        1.52,
        2.78,
        1.88,
        f"%{m['laptop_pct']:.1f}",
        "Dizüstü Kullanımı",
        "Dahili ön kamera ile 0 TL ek donanım varsayımını doğrudan doğrular.",
        accent=C_TEAL,
    )
    _add_kpi_card(
        s2,
        9.81,
        1.52,
        2.78,
        1.88,
        f"{lk['camera_discomfort']['mean']:.2f} / 5",
        "Kamera Gizlilik Endişesi",
        f"Katılımcıların %{lk['camera_discomfort']['high_pct']:.1f}'i yüksek endişeli → yerel işleme kritik.",
        accent=C_AMBER,
    )

    # Alt bölüm: 4 bilgi toplama yöntemi + tekrar üretilebilir boru hattı notu
    _add_textbox(s2, 0.75, 3.68, 11.8, 0.34, "Planlama Raporu (A.2.2) kapsamında yürütülen 4 bilgi toplama faaliyeti", size=16, bold=True, color=C_SLATE)
    methods = [
        ("1. Çevrim içi Anket", f"Google Forms üzerinden 16 soru ile {n_total} yanıt toplandı; ağrı, farkındalık, uyarı tercihi ve gizlilik ölçüldü."),
        ("2. Yüz Yüze Görüşme", "Öğrenci ve yazılımcılarla kısa görüşmeler yapılarak çalışma sırasındaki rahatsızlık ve bildirim beklentileri netleştirildi."),
        ("3. Gözlem", "Ders ve kodlama sırasında öne eğilme, ekrana yaklaşma ve yana kaykılma davranışları doğal ortamda incelendi."),
        ("4. Belge İnceleme", "KVKK (6698), Ekranlı Araçlar Yönetmeliği, RULA literatürü ve MediaPipe BlazePose teknik dokümanları tarandı."),
    ]
    for i, (mt, mb) in enumerate(methods):
        _add_insight_card(s2, 0.75 + i * 3.01, 4.12, 2.80, 1.92, mt, mb, accent=C_TEAL if i % 2 == 0 else C_NAVY)

    _add_rect(s2, 0.75, 6.24, 11.83, 0.62, C_TEAL_LIGHT, line_color=C_TEAL, line_pt=0.8)
    _add_textbox(
        s2,
        0.95,
        6.34,
        11.45,
        0.44,
        "Örneklem Notu: Mevcut bulgular pilot aşamadaki yanıtları yansıtmaktadır. Google Forms CSV çıktısı güncellendiğinde Python analiz scripti tüm grafik ve slaytları tek komutla yeniler.",
        size=12,
        bold=True,
        color=C_TEAL,
    )

    # ------------------------------------------------------------------
    # SLIDE 3 — B.2.1 · DEMOGRAFİ, EKRAN SÜRESİ VE CİHAZ
    # ------------------------------------------------------------------
    s3 = prs.slides.add_slide(blank)
    _add_header(s3, "B.2.1 · ANKET BULGULARI — PROFİL VE CİHAZ", "Katılımcı demografisi, ekran süresi ve cihaz tercihi", 3, total_slides)
    _add_picture_fit(s3, charts_dir / "01_demografi_ve_cihaz.png", 0.65, 1.38, 12.03, 3.95)
    _add_insight_card(
        s3,
        0.75,
        5.50,
        3.78,
        1.32,
        "Hedef Kitle Profili",
        f"Katılımcıların %{m['age_18_24_pct']:.1f}'i 18–24 yaş aralığında ve %{m['student_pct']:.1f}'i öğrencidir. Farklı meslek grupları için anket yayılımı sürdürülmektedir.",
        accent=C_NAVY,
    )
    _add_insight_card(
        s3,
        4.77,
        5.50,
        3.78,
        1.32,
        "Uzun Ekran Maruziyeti",
        f"Katılımcıların %{m['hours_4plus_pct']:.1f}'i günde 4 saat ve üzeri bilgisayar başındadır; kronik duruş bozukluğu riski yüksektir.",
        accent=C_AMBER,
    )
    _add_insight_card(
        s3,
        8.79,
        5.50,
        3.78,
        1.32,
        "Ön Kamera Varsayımı Doğrulandı",
        f"%{m['laptop_pct']:.1f} oranında dizüstü kullanımı, ek sensör olmadan dahili ön kamera ile analiz kararımızı doğrulamaktadır.",
        accent=C_TEAL,
    )

    # ------------------------------------------------------------------
    # SLIDE 4 — B.2.2 · AĞRI YAYGINLIĞI, FARKINDALIK VE VERİM
    # ------------------------------------------------------------------
    s4 = prs.slides.add_slide(blank)
    _add_header(s4, "B.2.2 · ANKET BULGULARI — PROBLEMİN DOĞRULANMASI", "Bölgesel ağrı yaygınlığı, düşük farkındalık ve verim kaybı", 4, total_slides)
    _add_picture_fit(s4, charts_dir / "02_agri_ve_verim.png", 0.65, 1.38, 12.03, 3.98)
    _add_insight_card(
        s4,
        0.75,
        5.50,
        3.78,
        1.32,
        f"%{m['any_pain_pct']:.1f} Ağrı Deneyimi",
        f"Sadece {m['no_pain_count']} katılımcı ağrı yaşamadığını belirtmiştir. Bel, boyun ve omuz şikâyetleri yaygın biçimde eş zamanlı görülmektedir.",
        accent=C_RED,
    )
    _add_insight_card(
        s4,
        4.77,
        5.50,
        3.78,
        1.32,
        f"Düşük Farkındalık ({lk['posture_awareness']['mean']:.2f}/5)",
        f"Katılımcıların %{lk['posture_awareness']['low_pct']:.1f}'i oturma farkındalığını düşük (1–2) puanlamıştır; yalnızca %{lk['posture_awareness']['high_pct']:.1f}'i yüksek (4–5) demektedir.",
        accent=C_TEAL,
    )
    _add_insight_card(
        s4,
        8.79,
        5.50,
        3.78,
        1.32,
        f"Yüksek Verim Kaybı ({lk['productivity_impact']['mean']:.2f}/5)",
        f"Katılımcıların %{lk['productivity_impact']['high_pct']:.1f}'i ağrının ders/çalışma verimini yüksek düzeyde (4–5) etkilediğini bildirmiştir.",
        accent=C_AMBER,
    )

    # ------------------------------------------------------------------
    # SLIDE 5 — B.2.3 · MEVCUT ÇÖZÜMLER VE ENGELLER
    # ------------------------------------------------------------------
    s5 = prs.slides.add_slide(blank)
    _add_header(s5, "B.2.3 · ANKET BULGULARI — MEVCUT ÇÖZÜM BOŞLUĞU", "Duruş düzeltme alışkanlıkları ve çözüm önündeki engeller", 5, total_slides)
    _add_picture_fit(s5, charts_dir / "03_mevcut_cozumler.png", 0.65, 1.38, 12.03, 3.95)
    _add_insight_card(
        s5,
        0.75,
        5.50,
        3.78,
        1.32,
        f"%{m['used_none_pct']:.1f} Hiçbir Araç Kullanmıyor",
        "Ağrı yaygınlığı yüksek olmasına rağmen çoğunluk henüz düzenli bir duruş takip aracına başvurmamıştır.",
        accent=C_RED,
    )
    _add_insight_card(
        s5,
        4.77,
        5.50,
        3.78,
        1.32,
        f"Giyilebilir Sensör: %{m['wearable_pct']:.1f}",
        "Giyilebilir cihaz tercih eden tek bir katılımcı yoktur; Planlama Raporu'ndaki maliyet ve konfor eleştirisi sahada doğrulanmıştır.",
        accent=C_AMBER,
    )
    _add_insight_card(
        s5,
        8.79,
        5.50,
        3.78,
        1.32,
        "Sıfır Maliyet ve Kolay Kurulum",
        "Pahalılık, rahatsızlık ve farkındalık eksikliği; ücretsiz, temassız ve arka planda sessizce çalışan yazılım ihtiyacını güçlendirmektedir.",
        accent=C_TEAL,
    )

    # ------------------------------------------------------------------
    # SLIDE 6 — B.2.4 · ÖZELLİK ÖNCELİKLERİ VE UYARI TERCİHLERİ
    # ------------------------------------------------------------------
    s6 = prs.slides.add_slide(blank)
    _add_header(s6, "B.2.4 · ANKET BULGULARI — ÖZELLİK VE UYARI TASARIMI", "Kullanıcıların öncelikli özellik ve bildirim beklentileri", 6, total_slides)
    _add_picture_fit(s6, charts_dir / "04_ozellik_ve_uyari.png", 0.65, 1.38, 12.03, 3.95)
    _add_insight_card(
        s6,
        0.75,
        5.50,
        3.78,
        1.32,
        f"1. Öncelik: {m['top_feature']} (%{m['top_feature_pct']:.1f})",
        "Anlık geri bildirim ve ek donanım gerektirmeme en güçlü değer önerileridir; günlük rapor ve egzersiz tamamlayıcıdır.",
        accent=C_TEAL,
    )
    _add_insight_card(
        s6,
        4.77,
        5.50,
        3.78,
        1.32,
        f"Görsel Bildirim: %{m['visual_included_pct']:.1f}",
        "Katılımcıların büyük çoğunluğu ekran bildirimini (tek başına veya sesle birlikte) tercih etmektedir → PyQt6 / OS Toast varsayılan.",
        accent=C_AMBER,
    )
    _add_insight_card(
        s6,
        8.79,
        5.50,
        3.78,
        1.32,
        f"Tercih Edilen Aralık: {m['top_interval']}",
        f"%{m['interval_10_20_pct']:.1f}'i 10–20 dk içinde uyarı istemektedir. Sabit duruş uyarısı varsayılan 20 dk ve kullanıcı ayarlı olacaktır.",
        accent=C_NAVY,
    )

    # ------------------------------------------------------------------
    # SLIDE 7 — B.2.5 · GİZLİLİK ENDİŞESİ VE KULLANICI KABULÜ
    # ------------------------------------------------------------------
    s7 = prs.slides.add_slide(blank)
    _add_header(s7, "B.2.5 · ANKET BULGULARI — KRİTİK RİSK: GİZLİLİK", "Kamera gizliliği algısı ve yerel işleme güvencesinin etkisi", 7, total_slides)
    _add_picture_fit(s7, charts_dir / "05_gizlilik_ve_kabul.png", 0.65, 1.35, 12.03, 3.72)

    # Açık uçlu yanıtlar kutusu
    _add_rect(s7, 0.75, 5.20, 7.65, 1.68, C_CARD, line_color=C_RED, line_pt=0.9)
    _add_rect(s7, 0.75, 5.20, 0.08, 1.68, C_RED, rounded=False)
    _add_textbox(s7, 0.96, 5.28, 7.30, 0.30, f"Açık Uçlu Katılımcı Geri Bildirimleri ({len(m['open_feedback'])} yanıtın tamamı gizlilik odaklı)", size=13, bold=True, color=C_RED)
    feedback_lines = []
    for resp in m["open_feedback"][:4]:
        short = resp if len(resp) <= 108 else resp[:105] + "..."
        feedback_lines.append(f'• "{short}"')
    _add_textbox(s7, 0.96, 5.60, 7.30, 1.22, "\n".join(feedback_lines), size=11, italic=True, color=C_SLATE)

    # Sağ taraf: Tasarım cevabı kartı
    _add_rect(s7, 8.62, 5.20, 3.96, 1.68, C_TEAL_LIGHT, line_color=C_TEAL, line_pt=0.9)
    _add_textbox(s7, 8.80, 5.28, 3.60, 0.30, "Mimari Güven Kararları", size=13.5, bold=True, color=C_TEAL)
    _add_textbox(
        s7,
        8.80,
        5.60,
        3.60,
        1.22,
        f"• Yerel güvence ile kesin ret %{m['priv_no_pct']:.1f}'e düşer.\n"
        f"• %{m['priv_maybe_pct']:.1f} kararsız kitle için: %100 offline çalışma, tek tıkla kamera kapatma, ham kare kaydetmeme ve açık kaynak şeffaflığı.",
        size=11.5,
        color=C_SLATE,
    )

    # ------------------------------------------------------------------
    # SLIDE 8 — B.2.6 · BULGUDAN GEREKSİNİME İZLENEBİLİRLİK MATRİSİ
    # ------------------------------------------------------------------
    s8 = prs.slides.add_slide(blank)
    _add_header(s8, "B.2.6 · BULGU → GEREKSİNİM İZLENEBİLİRLİĞİ", "Anket sonuçlarının sistem gereksinimlerine doğrudan yansıması", 8, total_slides)
    trace_rows = [
        [f"%{m['any_pain_pct']:.1f} ağrı + {lk['posture_awareness']['mean']:.2f}/5 farkındalık", "Çalışırken bozuk duruş fark edilmiyor", "Gerçek zamanlı 3 göstergeli duruş analizi ve kişisel kalibrasyon", "FR-02, FR-03"],
        [f"%{m['laptop_pct']:.1f} dizüstü, %{m['wearable_pct']:.1f} giyilebilir", "Ek donanım maliyet ve konfor engeli", "Mevcut 720p ön kamera + CPU üzerinde çalışan MediaPipe BlazePose", "NFR-01, NFR-04"],
        [f"Anlık uyarı (%{m['top_feature_pct']:.1f}), görsel (%{m['visual_included_pct']:.1f})", "Odak bölmeden zamanında uyarma", "Masaüstü bildirimi (Toast/notify-send) + opsiyonel sesli uyarı", "FR-04"],
        [f"{m['top_interval']} en çok tercih (%{m['top_interval_pct']:.1f})", "Kullanıcıya göre esnek uyarı sıklığı", "Bozuk duruş eşiği + 10/20/30/60 dk ayarlanabilir hareketsizlik uyarısı", "FR-04"],
        [f"Kamera endişesi {lk['camera_discomfort']['mean']:.2f}/5, %100 gizlilik yorumu", "İzlenme ve 3. taraf erişim kaygısı", "Sıfır ağ bağlantısı, RAM içi işleme, tek tık kamera kapatma, KVKK silme", "FR-01, FR-06, NFR-02"],
        ["Günlük rapor (%21,7) & egzersiz (%17,4)", "Uzun vadeli alışkanlık kazanımı", "Yerel SQLite duruş günlüğü + boyun/omuz/bel esneme rehberi", "FR-05, FR-07"],
    ]
    _add_table(
        s8,
        0.75,
        1.52,
        11.83,
        5.15,
        ["Anket Bulgusu", "Tespit Edilen İhtiyaç / Risk", "Alınan Tasarım & Sistem Kararı", "SRS Eşleşmesi"],
        trace_rows,
        [3.05, 2.78, 4.35, 1.65],
        font_size=11.5,
    )

    # ------------------------------------------------------------------
    # SLIDE 9 — BÖLÜM AYIRICI: DFD VE SRS
    # ------------------------------------------------------------------
    s9 = prs.slides.add_slide(blank)
    _set_bg(s9, C_TEAL)
    _add_textbox(s9, 0.86, 1.05, 11.5, 0.36, "ANALİZ FAZI • SİSTEM MODELLEME VE GEREKSİNİMLER", size=14.5, bold=True, color=C_WHITE)
    _add_textbox(s9, 0.86, 1.62, 11.4, 1.72, "Veri Akış Diyagramları (DFD)\nve Yazılım Gereksinimleri (SRS)", size=44, bold=True, color=C_WHITE)
    _add_rect(s9, 0.86, 3.62, 0.70, 0.045, C_WHITE, rounded=False)
    _add_textbox(s9, 0.86, 3.96, 11.2, 0.56, "Sistem veriyi nereden alır, nerede işler ve hangi fonksiyonel / kalite hedeflerini karşılar?", size=21, color=C_WHITE)

    div_items = [
        ("01", "Bağlam (DFD-0)", "Sistem sınırları, dış varlıklar ve sıfır ağ gizlilik mimarisi"),
        ("02", "Veri Akışı (DFD-1)", "5 çekirdek süreç ve 3 yerel SQLite veri deposunun etkileşimi"),
        ("03", "SRS Belirtimi", "Önceliklendirilmiş FR-01..07 ve NFR-01..04 gereksinim listesi"),
    ]
    for idx, (num, head, desc) in enumerate(div_items):
        x = 0.86 + idx * 3.92
        _add_rect(s9, x, 5.10, 3.55, 0.02, C_GOLD, rounded=False)
        _add_textbox(s9, x, 5.28, 0.55, 0.36, num, size=19, bold=True, color=C_GOLD)
        _add_textbox(s9, x + 0.52, 5.28, 3.05, 0.38, head, size=18.5, bold=True, color=C_WHITE)
        _add_textbox(s9, x, 5.84, 3.55, 0.90, desc, size=14.5, color=C_WHITE)

    # ------------------------------------------------------------------
    # SLIDE 10 — B.3.1 · BAĞLAM DİYAGRAMI (DFD-0)
    # ------------------------------------------------------------------
    s10 = prs.slides.add_slide(blank)
    _add_header(s10, "B.3.1 · YAPISAL ANALİZ — BAĞLAM DİYAGRAMI", "Sistem sınırları ve dış varlık etkileşimi (DFD Seviye 0)", 10, total_slides)
    _add_picture_fit(s10, charts_dir / "dfd_0_baglam.png", 0.65, 1.38, 12.03, 4.18)
    _add_insight_card(
        s10,
        0.75,
        5.68,
        3.78,
        1.16,
        "3 Dış Varlık",
        "Kullanıcı, Dahili Web Kamerası ve İşletim Sistemi Bildirim/Ses altyapısı; harici sunucu veya bulut yoktur.",
        accent=C_NAVY,
    )
    _add_insight_card(
        s10,
        4.77,
        5.68,
        3.78,
        1.16,
        "Bellek İçi Görüntü Akışı",
        "720p/30 FPS kareler yalnızca RAM üzerinde BlazePose ile işlenir; disk veya ağ katmanına aktarılmaz.",
        accent=C_AMBER,
    )
    _add_insight_card(
        s10,
        8.79,
        5.68,
        3.78,
        1.16,
        "Kullanıcı Denetimi",
        "KVKK açık rızası, tek tıkla kamera duraklatma ve veri silme komutları doğrudan sistem sınırından yönetilir.",
        accent=C_TEAL,
    )

    # ------------------------------------------------------------------
    # SLIDE 11 — B.3.2 · SEVİYE 1 VERİ AKIŞ DİYAGRAMI (DFD-1)
    # ------------------------------------------------------------------
    s11 = prs.slides.add_slide(blank)
    _add_header(s11, "B.3.2 · YAPISAL ANALİZ — VERİ AKIŞ DİYAGRAMI", "Çekirdek süreçler ve yerel veri depoları (DFD Seviye 1)", 11, total_slides)
    _add_picture_fit(s11, charts_dir / "dfd_1_veri_akisi.png", 0.55, 1.32, 12.23, 4.65)
    _add_rect(s11, 0.75, 6.08, 11.83, 0.78, C_CARD, line_color=C_BORDER, line_pt=0.8)
    _add_textbox(
        s11,
        0.95,
        6.16,
        11.45,
        0.64,
        "Veri Depoları (SQLite):  D1 kalibrasyon_profili (kişisel referans burun–omuz mesafesi, omuz genişliği, eğim)  ·  "
        "D2 durus_loglari (zaman damgalı skorlar ve ihlaller; ham görüntü YOK)  ·  D3 egzersiz_katalogu (boyun, omuz, bel kısa esneme rehberi).",
        size=11.5,
        color=C_SLATE,
    )

    # ------------------------------------------------------------------
    # SLIDE 12 — B.4.1 · SRS FONKSİYONEL GEREKSİNİMLER (FR)
    # ------------------------------------------------------------------
    s12 = prs.slides.add_slide(blank)
    _add_header(s12, "B.4.1 · YAZILIM GEREKSİNİM BELİRTİMİ (SRS)", "Fonksiyonel gereksinimler (FR-01 – FR-07)", 12, total_slides)
    fr_rows = [
        ["FR-01", "KVKK Açık Rıza ve İzin", "İlk açılışta kamera kullanımını açıklayan onay ekranı sunulmalı; onay olmadan kamera açılmamalıdır.", "Zorunlu"],
        ["FR-02", "Kişisel Kalibrasyon", "Kullanıcı dik otururken 30 kare ortalaması ile kişisel referans değerleri kaydedebilmelidir.", "Zorunlu"],
        ["FR-03", "Gerçek Zamanlı Duruş Analizi", "Burun–omuz mesafesi, omuz genişliği oranı ve omuz eğim açısı hesaplanıp 0–100 skor üretilmelidir.", "Zorunlu"],
        ["FR-04", "Yapılandırılabilir Uyarılar", "Sapma eşiği aşıldığında veya 10/20/30/60 dk sabit duruşta görsel (Toast/notify-send) ve opsiyonel sesli uyarı verilmelidir.", "Zorunlu"],
        ["FR-05", "Bölgesel Egzersiz Önerisi", "İhlal türüne göre (kamburlaşma, yaklaşma, yana eğilme) boyun/omuz/bel esneme önerisi gösterilmelidir.", "Yüksek"],
        ["FR-06", "Tek Tık Gizlilik & Veri Silme", "Kullanıcı tek tıkla kamerayı serbest bırakabilmeli, önizlemeyi gizleyebilmeli ve tüm SQLite verisini silebilmelidir.", "Zorunlu"],
        ["FR-07", "Günlük Rapor ve Skor Takibi", "Günlük ortalama duruş skoru, toplam ihlal sayısı ve en sık ihlal türü yerel veri tabanından raporlanmalıdır.", "Orta"],
    ]
    _add_table(
        s12,
        0.75,
        1.48,
        11.83,
        5.25,
        ["Kod", "Gereksinim Adı", "Fonksiyonel Tanım", "Öncelik"],
        fr_rows,
        [1.15, 2.75, 6.68, 1.25],
        font_size=11.5,
    )

    # ------------------------------------------------------------------
    # SLIDE 13 — B.4.2 · SRS FONKSİYONEL OLMAYAN GEREKSİNİMLER (NFR)
    # ------------------------------------------------------------------
    s13 = prs.slides.add_slide(blank)
    _add_header(s13, "B.4.2 · YAZILIM GEREKSİNİM BELİRTİMİ (SRS)", "Fonksiyonel olmayan gereksinimler (NFR) ve sistem kısıtları", 13, total_slides)
    nfr_cards = [
        (
            "NFR-01 · Performans ve Verimlilik",
            "• Duruş tespiti ve uyarı gecikmesi < 1 saniye olmalıdır.\n"
            "• Harici GPU gerektirmeden yalnızca CPU üzerinde ≥ 15–30 FPS çalışmalıdır.\n"
            "• Dakikalık özet kayıt ile 8 saatte ~480 satır (SQLite düşük disk yükü).",
            C_TEAL,
        ),
        (
            "NFR-02 · Gizlilik ve Güvenlik (KVKK)",
            "• %100 yerel (offline-first) çalışma; hiçbir ağ soketi veya harici sunucu kullanılmaz.\n"
            "• Ham kamera kareleri diske kaydedilmez; yalnızca sayısal metrikler saklanır.\n"
            "• Duraklatıldığında kamera donanımı işletim sistemine anında serbest bırakılır.",
            C_RED,
        ),
        (
            "NFR-03 · Kullanılabilirlik ve Erişim",
            "• Ek sensör maliyeti 0 TL; standart 720p dahili kamera yeterlidir.\n"
            "• İlk kalibrasyon en fazla 3 adımda (< 10 saniye) tamamlanabilmelidir.\n"
            "• Sistem tepsisi (tray) desteğiyle arka planda çalışma akışını bozmaz.",
            C_AMBER,
        ),
        (
            "NFR-04 · Taşınabilirlik ve Kapsam Kısıtları",
            "• Platformlar: Windows 10/11 ve Ubuntu 22.04 LTS (Python 3.10 + PyQt6).\n"
            "• Ortam ışığı ve oturma mesafesi değişimlerine karşı yeniden kalibrasyon desteklenir.\n"
            "• Kapsam dışı: Tıbbi teşhis, mobil uygulama ve bulut senkronizasyonu.",
            C_NAVY,
        ),
    ]
    positions = [(0.75, 1.50), (6.80, 1.50), (0.75, 4.28), (6.80, 4.28)]
    for (title, body, accent), (lx, ty) in zip(nfr_cards, positions):
        _add_rect(s13, lx, ty, 5.78, 2.48, C_CARD, line_color=C_BORDER, line_pt=0.9)
        _add_rect(s13, lx, ty, 5.78, 0.08, accent, rounded=False)
        _add_textbox(s13, lx + 0.24, ty + 0.22, 5.30, 0.38, title, size=16.5, bold=True, color=accent)
        _add_textbox(s13, lx + 0.24, ty + 0.68, 5.30, 1.66, body, size=13, color=C_SLATE)

    # ------------------------------------------------------------------
    # SLIDE 14 — B.5 · SONUÇ VE TASARIM FAZINA GEÇİŞ
    # ------------------------------------------------------------------
    s14 = prs.slides.add_slide(blank)
    _set_bg(s14, C_NAVY)
    if logo_path.exists():
        s14.shapes.add_picture(str(logo_path), Inches(11.55), Inches(0.65), width=Inches(0.95), height=Inches(0.95))
    _add_textbox(s14, 0.88, 0.78, 9.5, 0.30, "B.5 · ANALİZ FAZI ÇIKTILARI VE SONRAKİ ADIM", size=12.5, bold=True, color=C_AMBER)
    _add_textbox(s14, 0.88, 1.18, 10.2, 0.72, "Tasarım ve Uygulama Fazına Geçiş", size=36, bold=True, color=C_BG)

    summary_cards = [
        (
            "Tamamlanan Analiz Çıktıları",
            f"• Pilot anket analizi tamamlandı (N = {n_total}); yeni yanıtlar için otomatik CSV → Grafik → Sunum boru hattı kuruldu.\n"
            "• DFD-0 Bağlam Diyagramı ve DFD-1 Veri Akış Diyagramı oluşturuldu.\n"
            "• 7 fonksiyonel (FR) ve 4 fonksiyonel olmayan (NFR) SRS gereksinimi belirlendi.",
        ),
        (
            "Geliştirilen Çekirdek Yazılım Altyapısı",
            "• 3 göstergeli duruş motoru (burun–omuz, omuz genişliği, omuz eğimi) + kalibrasyon modülü kodlandı.\n"
            "• Yerel SQLite şeması, KVKK açık rıza & veri silme ve PyQt6 masaüstü arayüzü hazırlandı.\n"
            "• Birim testleri (pytest) ile doğrulama hattı oluşturuldu.",
        ),
        (
            "Sonraki Adımlar (12–31 Aralık 2026)",
            "• Anket örneklem sayısını artırıp (hedef N ≥ 60) nihai istatistikleri tek komutla güncellemek.\n"
            "• Farklı ışık ve mesafe senaryolarında (Windows 10/11 & Ubuntu 22.04) doğruluk testleri yapmak.\n"
            "• 31 Aralık final teslimi için çalışan uygulama ve test raporunu tamamlamak.",
        ),
    ]
    for i, (ct, cb) in enumerate(summary_cards):
        lx = 0.88 + i * 3.92
        _add_rect(s14, lx, 2.25, 3.68, 3.45, RGBColor(0x1B, 0x28, 0x45), line_color=C_TEAL, line_pt=1.0)
        _add_rect(s14, lx, 2.25, 3.68, 0.07, C_AMBER if i == 1 else C_TEAL, rounded=False)
        _add_textbox(s14, lx + 0.22, 2.48, 3.24, 0.56, ct, size=15.5, bold=True, color=C_GOLD)
        _add_textbox(s14, lx + 0.22, 3.12, 3.24, 2.44, cb, size=12.5, color=C_BG)

    _add_rect(s14, 0.88, 6.12, 11.55, 0.02, C_AMBER, rounded=False)
    _add_textbox(s14, 0.88, 6.32, 7.5, 0.48, "Teşekkürler, sorularınız?", size=24, bold=True, color=C_BG)
    _add_textbox(
        s14,
        8.20,
        6.42,
        4.25,
        0.34,
        "Analiz Teslimi: 11 Aralık 2026 · Final: 31 Aralık 2026",
        size=12,
        color=C_MUTED,
        align=PP_ALIGN.RIGHT,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(output_path))
    return output_path


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Analiz Fazı PowerPoint Sunumu Üreticisi")
    parser.add_argument("--metrics", type=Path, default=root / "anket_analiz" / "charts" / "summary_metrics.json")
    parser.add_argument("--charts-dir", type=Path, default=root / "anket_analiz" / "charts")
    parser.add_argument("--logo", type=Path, default=root / "assets" / "esogu_logo.png")
    parser.add_argument(
        "--output",
        type=Path,
        default=root / "Yapay Zekâ Destekli Ergonomi Asistanı – Analiz Fazı.pptx",
    )
    args = parser.parse_args()
    out = build_presentation(args.metrics, args.charts_dir, args.logo, args.output)
    print(f"Analiz Fazı sunumu oluşturuldu: {out}")


if __name__ == "__main__":
    main()
