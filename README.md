# Yapay Zekâ Destekli Postür Ergonomisi Asistanı

**Eskişehir Osmangazi Üniversitesi — Bilgisayar Mühendisliği Bölümü**  
**152116025 – Tasarım Süreçleri (2026–2027)**  
**Danışman:** Dr. Yıldıray ANAGÜN  
**Ekip:** Görkem GÖKSEL (Grup Koordinatörü), Oğuzhan KIR, Arda Erdoğan DURAN, Kaan Deniz YÜRÜK, Uğurcan KAYA

---

## Proje Yapısı

```
.
├── Ergonomi_Asistani_Planlama_Raporu.pdf                     # Planlama Fazı Raporu
├── Yapay Zekâ Destekli Ergonomi Asistanı – Planlama Fazı.pptx# Planlama Fazı Sunumu
├── Yapay Zekâ Destekli Ergonomi Asistanı – Analiz Fazı.pptx  # Analiz Fazı Sunumu (otomatik üretilir)
├── veriler.pdf                                               # Pilot anket çıktısı (N=24)
├── GRUP 13 final hazırlık rehberi.md                         # Final sunumu hazırlık rehberi
├── ergonomi_asistani.spec                                    # PyInstaller yapılandırması (Windows/macOS/Linux)
├── requirements.txt                                          # Sabitlenmiş bağımlılıklar (mediapipe==0.10.21)
├── .github/workflows/
│   ├── build-windows-exe.yml                                 # GitHub Actions otomatik Windows .exe derleyici
│   └── build-linux-macos.yml                                 # Ubuntu testleri + Linux/macOS paketleme
├── assets/
│   ├── logo.png                                              # Uygulama logosu (omurga + sütun grafiği işareti)
│   ├── logo.ico                                              # Logonun çoklu çözünürlüklü Windows ikonu
│   ├── esogu_logo.png                                        # ESOGÜ kurum amblemi (rapor/sunum, yedek ikon)
│   └── esogu_logo.ico                                        # Çoklu çözünürlüklü Windows .exe ikonu
├── scripts/
│   ├── generate_logo.py                                      # Uygulama logosunu PNG + .ico olarak üretir
│   ├── generate_icon.py                                      # PNG -> .ico ikon üretici
│   ├── benchmark_cpu.py                                      # Eski ve yeni mimarinin CPU karşılaştırması
│   ├── build_windows.bat                                     # Tek tıkla Windows .exe derleme betiği
│   └── build_unix.sh                                         # Ubuntu/Linux ve macOS derleme betiği
├── anket_analiz/                                             # Tekrar çalıştırılabilir anket + sunum boru hattı
│   ├── data/
│   │   ├── anket_ozet_24.json                                # veriler.pdf (24 yanıt) yapılandırılmış veri
│   │   └── ornek_google_forms.csv                            # Google Forms CSV dışa aktarım şablonu
│   ├── charts/                                               # Otomatik üretilen grafikler, DFD'ler ve rapor
│   ├── analyze_survey.py                                     # JSON / Google Forms CSV analiz + grafik üretici
│   ├── generate_dfd_diagrams.py                              # DFD-0 (Bağlam) ve DFD-1 diyagram üretici
│   ├── build_analiz_sunumu.py                                # 14 slaytlık Analiz Fazı .pptx üretici
│   └── update_all.py                                         # Tek komutla tüm analiz + sunum güncelleyici
├── src/                                                      # Postür Ergonomisi Asistanı masaüstü uygulaması
│   ├── config.py                                             # Eşik ayarları, %LOCALAPPDATA% DB yolu, sys._MEIPASS
│   ├── posture_metrics.py                                    # 3 duruş göstergesi, kalibrasyon ve karar motoru
│   ├── pose_detector.py                                      # OpenCV + MediaPipe BlazePose & Demo simülatörü
│   ├── database.py                                           # Yerel SQLite (D1, D2, D3), CSV dışa aktarma ve KVKK veri silme
│   ├── exercises.py                                          # Boyun, omuz, bel esneme egzersiz kataloğu
│   ├── notifier.py                                           # Windows / Linux / macOS bildirimleri ve sesli uyarı
│   ├── logger.py                                             # KVKK uyumlu yerel olay günlüğü (ergonomi.log)
│   ├── text_overlay.py                                       # Önizleme üzerindeki Türkçe metin çizimi
│   ├── main.py                                               # GUI ve başsız/demo giriş noktası (LC_NUMERIC='C')
│   └── ui/
│       ├── consent_dialog.py                                 # 6698 KVKK açık rıza diyaloğu
│       ├── help_dialog.py                                    # F1 yardım ve klavye kısayolları penceresi
│       ├── detector_worker.py                                # Kamera ve poz kestirimi iş parçacığı
│       ├── theme.py                                          # Açık / koyu tema
│       ├── widgets.py                                        # Skor halkası, eğilim grafiği gibi bileşenler
│       ├── exercise_panel.py                                # Geri sayımlı egzersiz kartları ve video bağlantıları
│       └── main_window.py                                    # PyQt6 arayüzü + sistem tepsisi
└── tests/                                                    # pytest birim, entegrasyon, sistem ve kabul testleri
```

---

## 1. Windows Üzerinde Bağımsız `.exe` Derleme ve Çalıştırma

Uygulama **PyInstaller** ile arka planda konsol penceresi açmadan (`console=False` / `--windowed`) ve ESOGÜ ikonuyla çalışacak şekilde yapılandırılmıştır.

### Yöntem A — Windows 10/11 Üzerinde Tek Tıkla Yerel Derleme
> **Ön Koşul:** Windows 10/11 üzerinde **Python 3.10 – 3.12** kurulu olmalıdır (`mediapipe==0.10.21` resmi tekerlek desteği için).

Proje klasöründe Komut İstemi (CMD) veya PowerShell açarak (veya doğrudan dosyaya çift tıklayarak) çalıştırın:

```bat
REM 1) Varsayılan: Taşınabilir Klasör Modu (onedir — En hızlı açılış, önerilen)
scripts\build_windows.bat

REM 2) Tek Dosya Modu (onefile — Tek bir .exe dosyası olarak paylaşım için)
scripts\build_windows.bat onefile

REM 3) Her iki çıktıyı birden üretmek için:
scripts\build_windows.bat both
```

Betik otomatik olarak `.venv_win` sanal ortamını kurar, `requirements.txt` paketlerini yükler, `.ico` ikonunu üretir, `pytest` birim testlerini çalıştırır ve çıktıları hazırlar:

| Mod | Çıktı Konumu | Özellik |
| :--- | :--- | :--- |
| **`onedir` (Varsayılan)** | `dist\ErgonomiAsistani\ErgonomiAsistani.exe` | Açılışta `%TEMP%` açma gecikmesi yoktur (~1 sn açılış). Klasörü `.zip` olarak paylaşabilirsiniz. |
| **`onefile`** | `dist\ErgonomiAsistani.exe` | MediaPipe, PyQt6 ve OpenCV dosyaları tek `.exe` içindedir. Hafif poz modeli için [Bölüm 7](#7-gizlilik-ve-ağ-kullanımı)'ye bakın. |

### Yöntem B — Ubuntu / Linux Üzerinden GitHub Actions ile Otomatik `.exe` Üretme
Proje GitHub'a gönderildiğinde `.github/workflows/build-windows-exe.yml` iş akışı `windows-latest` sunucusunda otomatik çalışır:
1. GitHub deponuzda **Actions → Build Windows EXE** sekmesine gidin (veya **Run workflow** butonuna basın).
2. Tamamlanan iş akışının altındaki **Artifacts** bölümünden:
   - `ErgonomiAsistani-Windows-Portable-onedir` (hızlı açılan taşınabilir klasör) veya
   - `ErgonomiAsistani-Windows-SingleExe-onefile` (tek dosya `.exe`) paketini indirin.

### `.exe` Dosyasını Çalıştırma (Gerçek Kamera ve Demo Modu)
- **Gerçek Web Kamerası ile Çalıştırma:** `ErgonomiAsistani.exe` dosyasına çift tıklayın.
- **Kamerasız Demo / Sunum Modunda Çalıştırma:** Aynı klasörde otomatik oluşturulan `Demo_Modunda_Calistir.bat` dosyasına çift tıklayın veya terminalden çalıştırın:
  ```bat
  ErgonomiAsistani.exe --demo
  ```
- **Yerel Veri Tabanı Konumu:** Salt-okunur dizinlerde yetki hatası oluşmaması için SQLite verileri otomatik olarak kullanıcı dizininde tutulur:
  - **Windows:** `%LOCALAPPDATA%\ErgonomiAsistani\ergonomi.db`
  - **macOS:** `~/Library/Application Support/ErgonomiAsistani/ergonomi.db`
  - **Linux:** `$XDG_DATA_HOME/ergonomi_asistani/ergonomi.db` (`~/.local/share/...`)

---

## 1.B Ubuntu / Linux ve macOS Üzerinde Paketleme

PyInstaller çapraz derleme yapmaz: her işletim sistemi kendi üzerinde derlenir. Aynı
`ergonomi_asistani.spec` dosyası üç platformda da çalışır; ikon biçimini ve macOS
uygulama paketini kendisi seçer.

### Ubuntu 22.04 / 24.04
```bash
# Qt6 ve OpenCV çalışma zamanı kütüphaneleri (tek seferlik)
sudo apt install -y python3-venv libgl1 libegl1 libxkbcommon-x11-0 \
     libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-shape0 libnotify-bin

bash scripts/build_unix.sh            # onedir (önerilen)
bash scripts/build_unix.sh onefile    # tek dosya
```
Çıktı: `dist/ErgonomiAsistani/ErgonomiAsistani` (taşınabilir klasör) ve kamerasız
sunum için `dist/ErgonomiAsistani/demo_modunda_calistir.sh`.

### macOS 11+
```bash
bash scripts/build_unix.sh
```
Çıktı: `dist/ErgonomiAsistani.app`. Paket, `Info.plist` içinde
`NSCameraUsageDescription` anahtarını taşır; macOS kamera iznini bu açıklama
olmadan vermez. Uygulama ilk açılışta bir kez kamera izni ister.

> **Not:** İmzasız bir `.app` ilk açılışta Gatekeeper tarafından engellenebilir;
> **Sağ tık → Aç** ile bir defaya mahsus onaylamanız yeterlidir.

### Her İki Platformda Otomatik Üretim
`.github/workflows/build-linux-macos.yml` iş akışı her gönderimde Ubuntu üzerinde
testleri koşar, ardından Ubuntu ve macOS paketlerini **Actions → Artifacts**
bölümüne yükler.

---

## 2. Python Kaynak Kodundan Çalıştırma (Geliştirme Ortamı)

```bash
pip install -r requirements.txt

# Masaüstü uygulaması (Gerçek Kamera + MediaPipe + PyQt6)
python3 -m src.main

# Kamerasız Demo Modu (PyQt6 GUI)
python3 -m src.main --demo

# Terminal / Başsız Demo Modu (PyQt6 ve MediaPipe olmadan doğrulama)
python3 -m src.main --demo --headless --duration 12

# Farklı bir kamerayla açma (seçim arayüzden de yapılabilir)
python3 -m src.main --camera 1
```

### Klavye Kısayolları

| Kısayol | İşlev |
| :--- | :--- |
| `F1` | Yardım ve kısayollar penceresini açar |
| `Ctrl+1` / `Ctrl+2` / `Ctrl+3` | Canlı İzleme, Egzersiz Rehberi ve Günlük Rapor sayfalarına geçer |
| `Ctrl+M` | Kamerayı başlatır veya durdurur |
| `Ctrl+K` | Kalibrasyonu başlatır (kamera açıkken) |
| `Ctrl+R` | Günlük ve haftalık raporu yeniler |
| `Ctrl+E` | Duruş kayıtlarını CSV olarak dışa aktarır |

### Kamera Seçimi

Birden fazla kamera varsa Canlı İzleme sayfasındaki listeden **Kamera 0–3** seçilebilir.
Seçim kaydedilir; izleme sürerken yapılan değişiklik bir sonraki başlatmada uygulanır.

### Raporu CSV Olarak Dışa Aktarma

Günlük Rapor sayfasındaki düğme veya `Ctrl+E`, tüm duruş kayıtlarını UTF-8 (BOM)
kodlamalı, virgülle ayrılmış bir `.csv` dosyasına yazar. Saatler yerel saattir, ihlal adları
Türkçedir. Excel tüm sütunları tek sütunda gösterirse dosyayı **Veri → Metinden/CSV'den**
ile açıp ayırıcı olarak virgülü seçin.

---

## 3. Anket Verisi Arttığında Tek Komutla Güncelleme

Google Forms anketinizdeki yanıt sayısı arttığında `.csv` olarak indirip `anket_analiz/data/` klasörüne koyun ve çalıştırın:

```bash
python3 anket_analiz/update_all.py --input anket_analiz/data/anket_yeni.csv
```

Bu komut tüm istatistikleri, 5 anket grafiğini, özet raporu ve `Yapay Zekâ Destekli Ergonomi Asistanı – Analiz Fazı.pptx` sunumunu tek seferde günceller.

---

## 4. Testleri Çalıştırma

```bash
pytest -v
```

Testlerin tamamı çevrimdışı çalışır. Tek istisna, egzersiz videolarının hâlâ
yayında olduğunu sınayan testtir; ağ gerektirdiği için varsayılan olarak atlanır:

```bash
ERGONOMI_AG_TESTI=1 pytest tests/test_exercise_videos.py -v
```

Video bağlantıları zamanla kaldırılabilir; bu testi ara ara çalıştırıp ölü
bağlantıları `src/exercises.py` içinden güncellemek yeterlidir.

## 5. Uygulama Logosu

Logo elle çizilmiş bir dosya değil, betikten üretilir:

```bash
python scripts/generate_logo.py     # assets/logo.png + assets/logo.ico
```

İşaret, beş omurun yatayda kayarak omurganın doğal **S eğrisini** çizmesinden
oluşur (boyunda öne, sırtta arkaya, belde tekrar öne). Ergonomide hedef "dümdüz
sırt" değil nötr S eğrisi olduğu için mesaj bilinçlidir. Aynı biçim rapor
sekmesindeki haftalık sütun grafiğinin motifidir: tek işaret, iki anlam.

Renkler `src/ui/theme.py` paletinden gelir; oran veya renk değiştirmek için
betikteki sabitleri düzenleyip komutu yeniden çalıştırmak yeterlidir.

ESOGÜ amblemi (`assets/esogu_logo.png`) ayrı durur, bu logo onun yerine geçmez:
kurum amblemi rapor ve sunum içindir ve uygulama ikonu bulunamazsa yedek olarak
kullanılır.

## 6. Egzersiz Videoları

Her egzersiz kartında, hareketin nasıl yapıldığını gösteren herkese açık bir
YouTube videosuna giden **▸ Video** düğmesi vardır. Video **uygulamanın içinde
oynatılmaz**; düğme bağlantıyı kullanıcının kendi tarayıcısında açar.

Bu bilinçli bir tercihtir:

- Gömülü bir oynatıcı (`QWebEngineView`) yaklaşık 150 MB bağımlılık getirir ve
  üç platformda paketlemeyi zorlaştırır.
- Daha önemlisi, gömülü oynatıcı Google'ın izleme betiklerini uygulamanın içine
  taşır ve uygulamanın "çevrimdışı, %100 yerel" güvencesini geçersiz kılar.

## 7. Gizlilik ve Ağ Kullanımı

Kamera görüntüsü yalnızca bellekte işlenir; diske yazılmaz ve hiçbir yere gönderilmez.
Duruş verileri de bilgisayardan çıkmaz. İnternete yalnızca iki durumda çıkılır:

1. **Poz modelinin indirilmesi:** Kullanılan hafif model (`pose_landmark_lite.tflite`)
   MediaPipe kurulum paketinde yer almaz. Dosya bulunamazsa kamera ilk başlatıldığında
   Google'ın sunucusundan bir kez indirilir; dosya yerinde kaldıkça yeniden indirilmez.
   Bu adımda yalnızca model alınır. İlk kullanımda bağlantı yoksa izleme başlamaz.
2. **▸ Video düğmesi:** Kullanıcı bastığında YouTube bağlantısı, uygulamanın dışında,
   kullanıcının kendi tarayıcısında açılır.

### Yerel Olay Günlüğü

Sorun gidermek için veri tabanıyla aynı klasörde `ergonomi.log` tutulur (en fazla 512 KB
ve iki yedek). Günlüğe izlemenin başlaması ve durması, kalibrasyon sonucu, tamamlanan
egzersizin kodu, dışa aktarılan kayıt sayısı ve teknik hatalar yazılır; görüntü, vücut
noktaları veya duruş skoru yazılmaz.

### Verileri Silme

Günlük Rapor sayfasındaki silme düğmesi, onay alındıktan sonra duruş kayıtlarını,
kalibrasyonu, egzersiz geçmişini, rıza kaydını, tercihleri ve olay günlüğünü siler.
Dışa aktardığınız CSV dosyaları silinmez; onları kendiniz silmelisiniz.
