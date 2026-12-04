# Yapay Zekâ Destekli Postür Ergonomisi Asistanı

Bilgisayar başında çalışırken web kamerasıyla oturuşunuzu izleyen, hatalı duruş uzun sürdüğünde
uyaran ve kısa esneme hareketleri öneren masaüstü uygulaması. Tüm analiz **bilgisayarınızda**
yapılır: kamera görüntüsü diske kaydedilmez ve internete gönderilmez.

> ESOGÜ Bilgisayar Mühendisliği — 152116025 Tasarım Süreçleri dersi projesi
> Danışman: Dr. Yıldıray ANAGÜN

## Özellikler

- **Rıza ekranı:** Kamera, kullanıcı aydınlatma metnini onaylamadan açılmaz. Onay verilmezse uygulama yalnızca 45 dakikada bir mola hatırlatır.
- **10 saniyelik kalibrasyon:** Doğru oturuşunuz referans olarak kaydedilir. Ölçümler bu referansa göre yapılır, bu yüzden boy, kamera yeri ve açısı sorun olmaz.
- **Üç gösterge** (MediaPipe ile burun ve omuz noktalarından hesaplanır):

  | Gösterge | Neyi yakalar |
  |---|---|
  | Burun–omuz oranı | Öne eğilme / baş düşmesi |
  | Omuz genişliği | Ekrana fazla yaklaşma |
  | Omuz eğimi | Yana eğilme |

- **Gecikmeli uyarı:** Hatalı duruş 30 saniye kesintisiz sürerse bildirim gelir. Kısa hareketler uyarı üretmez. Aynı uyarı en erken 5 dakika sonra tekrarlanır.
- **Egzersiz önerisi:** Uyarının türüne uygun kısa bir esneme hareketi önerilir; "Tamamladım" ile kaydedilir.
- **Günlük rapor:** Dakikalık ortalama skor, düzgün duruş süresi, en uzun düzgün seri, uyarı sayıları ve saatlik dağılım. İsterseniz CSV olarak dışa aktarabilirsiniz.
- **Sistem tepsisi:** Pencereyi kapatınca arka planda çalışmaya devam eder. Tepsi simgesinin rengi duruşunuzu gösterir.
- **Tek tıkla duraklatma** ve **Ayarlar → Tüm verilerimi sil**.

## Kurulum

Python 3.10 veya üzeri gerekir (Windows 10/11 ve Ubuntu 22.04 üzerinde hedeflenmiştir).

```bash
git clone https://github.com/Kronossoo/Ergonomi-Asistani-Tasarim-Surecleri.git
cd Ergonomi-Asistani-Tasarim-Surecleri
python -m venv .venv
# Windows:  .venv\Scripts\activate
# Linux:    source .venv/bin/activate
pip install -e .
```

## Çalıştırma

```bash
postur-asistani
# veya
python -m postur_asistani
```

İlk açılışta sırasıyla rıza ekranı ve kalibrasyon gelir. Kalibrasyonda sırtınız dik, ekrana bir
kol boyu uzakta oturun; yüzünüz ve iki omzunuz görüntüde olsun.

**Poz modeli hakkında:** mediapipe 0.10.15 ve sonrasında eski `mp.solutions` arayüzü kaldırıldığı için
uygulama yeni `PoseLandmarker` arayüzünü kullanır. Bu arayüzün model dosyası
(`pose_landmarker_lite.task`, ~5 MB) ilk çalıştırmada **bir kez** Google'ın MediaPipe deposundan
indirilir ve veri klasörüne kaydedilir. Uygulamanın kullandığı tek ağ bağlantısı budur; internet
yoksa dosyayı elle indirip hata mesajında gösterilen klasöre koyabilirsiniz.

## Veriler nerede tutulur?

| Sistem | Klasör |
|---|---|
| Windows | `%APPDATA%\PosturAsistani\` |
| Linux | `~/.local/share/postur-asistani/` |

`ergonomi.db` (SQLite) içinde yalnızca şunlar bulunur: rıza tarihi, kalibrasyon referansı, ayarlar,
dakikalık skorlar, uyarı kayıtları ve egzersiz geçmişi. **Görüntü yoktur.**

## Kod yapısı ve analiz raporuyla eşleşme

Modüller, analiz raporundaki mantıksal veri akış şemasının işlemlerine göre ayrılmıştır
(rapor: [`docs/02_Analiz_Raporu.pdf`](docs/02_Analiz_Raporu.pdf)).

| İşlem (analiz raporu) | Modül |
|---|---|
| 1 Profil ve rıza kaydı | `ui/app.py` → `RizaDiyalogu`, `database.riza_kaydet` |
| 2 Kalibrasyon | `calibration.py`, `ui/app.py` → `KalibrasyonDiyalogu` |
| 3 Poz kestirimi | `pose.py` |
| 4.1–4.2 Ölçüm noktaları ve göstergeler | `metrics.py` |
| 4.3–4.4 Referansla karşılaştırma, süre kontrolü | `decision.py`, `engine.py` |
| 5 Uyarı gönderme | `notifier.py` |
| 6 Egzersiz önerme | `exercises.py` |
| 7 Günlük rapor | `report.py`, `ui/app.py` → `RaporDiyalogu` |
| 8 Ayarlar ve veri silme | `database.py`, `ui/app.py` → `AyarlarDiyalogu` |

| Veri deposu | Tablo |
|---|---|
| VT1 Kalibrasyon profili | `kalibrasyon_profili` |
| VT2 Duruş logları | `durus_loglari` |
| VT3 Egzersiz | `egzersiz`, `egzersiz_gecmisi` |

```
src/postur_asistani/
├── config.py        Eşikler ve varsayılan ayarlar
├── metrics.py       Üç göstergenin hesabı
├── decision.py      İhlal tespiti, 30 sn gecikme, skor
├── engine.py        Kare başına izleme akışı (kamerasız test edilebilir)
├── calibration.py   10 sn referans toplama
├── pose.py          OpenCV + MediaPipe
├── monitor.py       Kamera döngüsü (QThread)
├── database.py      SQLite (VT1–VT3)
├── exercises.py     Egzersiz rehberi
├── notifier.py      Bildirim ve ses
├── report.py        Günlük rapor, CSV
└── ui/app.py        PyQt6 arayüzü
```

Eşik değerleri (`config.py`) analiz raporundaki önerilerdir. Prototip denemeleri ve JAD
oturumlarından sonra güncellenmelidir.

## Testler

```bash
pip install pytest
python -m pytest
```

Testler kamera, MediaPipe veya Qt gerektirmez; yapay vücut noktalarıyla göstergeleri, karar
mantığını, veritabanını, kalibrasyonu ve raporu sınar. GitHub Actions her push'ta testleri
Windows ve Ubuntu üzerinde çalıştırır.

## Uyarı

Bu uygulama tıbbi bir cihaz değildir. Önerilen hareketler genel bilgilendirme amaçlıdır; ağrınız
varsa bir sağlık uzmanına danışın.

## Ekip

| Öğrenci No | Ad Soyad |
|---|---|
| 152120231126 | Görkem Göksel |
| 152120231123 | Oğuzhan Kır |
| 152120231064 | Arda Erdoğan Duran |
| 152120231090 | Kaan Deniz Yürük |
| 152120241050 | Uğurcan Kaya |
