# GRUP 13 final hazırlık rehberi

Dec 19, 2026 · @oghznnkr

## Durum özeti

Yazılım teslime hazır durumda; finali riske atan şey kod değil, raporların koda ve birbirine uymaması ile gerçek ölçüm verisinin eksikliği. Final teslimi planlama raporuna göre 31 Aralık 2026; bugünden 12 gün var (tarihi ders sayfasından teyit edin).

| Parça | Durum | Kanıt |
| --- | --- | --- |
| Masaüstü uygulaması (src/) | Çalışıyor | Demo modu başsız ve arayüzlü açıldı; kalibrasyon, canlı skor, uyarı, egzersiz ve rapor ekranları görüldü |
| Birim testleri (tests/) | 132 geçti, 1 atlandı | `pytest -v`, 21 test dosyası; atlanan test ağ gerektiren video bağlantısı testi |
| Planlama raporu | Teslim edildi | 17 sayfa; aşağıda 9 düzeltme |
| Analiz raporu ve sunumu | Teslim edildi | 29 sayfa, 26 slayt; aşağıda 14 düzeltme |
| Tasarım, uygulama, test bölümleri | Yok | Final raporda yazılması gerekiyor |
| Gerçek kamera ölçümleri | Final yazılım için yok | Analizdeki 23 FPS / 0,35–0,55 sn değerleri prototipe ait |

Testleri ben Linux’ta Python 3.13 ile koştum; `requirements.txt` MediaPipe 0.10.21’i sabitliyor, bende 0.10.32 vardı. Birim testleri MediaPipe’a dokunmadığı için sonuç etkilenmez, ama raporda sizin Windows makinenizdeki koşuyu (Python sürümüyle birlikte) raporlayın.

**Hiçbir ölçüm sonucunu ben üretmedim.** Rehberde ve sunumda sayı gereken yerler `[ÖLÇÜLECEK]` olarak bırakıldı; bu değerleri kendi koşularınızdan doldurun.

## Final rapor iskeleti

Aynı danışmanın 2020’deki örnek final raporu bölüm yapısını veriyor: A Planlama, B Analiz, C Tasarım, D Uygulama, E Sonuç ve Öneriler. Aşağıdaki iskelet bu yapıyı birebir izliyor ve her başlığın altına bizim projede ne yazılacağını koyuyor. Örnek 2019-2020 döneminden ve başka bir dersten (Engineering Research on Database Apps); FinalRaporIcerik v2.3 bulunursa başlıkları yine onunla karşılaştırın.

Örneği yapı için kullanın, içerik çıtası için değil. Oradaki “Gözlem” bölümü aslında gözlem değil, bulguların özeti; performans testi tek cümlelik bir iddia. Sizin anket ve ölçüm ayrıntınız bunun üstünde, o seviyeyi koruyun.

1. Kapak (ders kodu dahil), İçindekiler
2. A. Planlama: düzeltilmiş planlama raporu. A.1’e İngilizce **ABSTRACT** ve **Keywords** ekleyin; örnekte var, sizin planlamanızda yok
3. B. Analiz: düzeltilmiş analiz raporu, B.1.4 Gözlem dahil
4. C. Tasarım
   1. C.1 Sistem Tasarımı: mimari şema (kamera → poz kestirimi → duruş kararı → bildirim / veri tabanı / arayüz), ağsız çalışma ve video düğmesi istisnası, üç gösterge ve uyarı algoritması
   2. C.2 Kullanıcı ve Sistem Arayüzü Tasarımları: ekran listesi ve akışı (rıza, canlı izleme, egzersiz, rapor, sistem tepsisi); her ekranın karşıladığı İG
   3. C.3 Test Tasarımı: C.3.1 gereksinimlerden test hedefleri (< 1 sn, ≥ 15 FPS, 0 ağ bağlantısı, 8 sn tolerans…); C.3.2 fonksiyonel test tasarımı (C.3.2.1 birim: pytest, modül başına ne kontrol ediliyor; C.3.2.2 entegrasyon: kamera iş parçacığı → analiz → veri tabanı → bildirim, demo moduyla uçtan uca); C.3.3 performans test tasarımı (FPS, gecikme, CPU protokolü; doğruluk ve kabul testi tasarımı da burada)
   4. C.4 Yazılım Tasarımı: C.4.1 tasarım kalıpları, yalnızca kodda gerçekten olanlar (dedektör fabrikası `detector_factory`; aynı arayüzü sunan `MediaPipePoseDetector` ve `SyntheticDemoDetector`; Qt sinyal-yuva; ayrı iş parçacığındaki işçi ve `frame_consumed` ile geri basınç; dataclass değer nesneleri). C.4.2 UML: sınıf diyagramı (PostureAnalyzer, CalibrationCollector, LocalDatabase, LocalNotifier, DetectorWorker, MainWindow, iki dedektör) ve bir sıra diyagramı (kare → değerlendirme → uyarı)
   5. C.5 Veri Tabanı Tasarımı: C.5.1 isterler dökümü; C.5.2 E/R diyagramı (6 tablo, tek ilişki egzersiz\_gecmisi → egzersiz); C.5.3 saklı yordam, tetikleyici, kısıtlar (SQLite’ta saklı yordam yok, tetikleyici kullanılmıyor; PK, NOT NULL, FK ve 2 indeks var)
   6. C.6 Donanım Tasarımı: donanım gerçeklemesi yok; tek gereksinim web kamerası ve konumu
5. D. Uygulama
   1. D.1 Tasarımların karşılanmasının değerlendirilmesi: izlenebilirlik matrisi (İG → modül → test → sonuç) ve analizden sonra değişenler
   2. D.2 Kullanıcı ve sistem arayüzü gerçeklemeleri: ekran görüntüleri ve açıklamaları
   3. D.3 Gerçeklenen testler: D.3.1 fonksiyonel (birim 132/133, entegrasyon senaryoları), D.3.2 performans (ölçülen değerler), doğruluk ve kabul testi sonuçları
   4. D.4 Yazılım, veri tabanı ve donanım gerçeklemeleri: kütüphane sürümleri, paketleme (.exe, Linux/macOS), veri tabanı konumu; donanım yok
6. E. Sonuç ve Öneriler: hedef / ölçülen tablosu, sınırlılıklar, gelecek çalışma
7. Referanslar: tek birleşik liste
8. Ekler (örnekte yok, öneriyorum): anket formu, test çıktıları, yapay zekâ kullanım beyanı

Numaralandırma: Örnek rapor şekil ve tabloları baştan sona düz numaralıyor (Şekil 1–59). Siz de öyle yapabilirsiniz, ama planlama ve analizi birleştirince iki rapordaki “Tablo 1” ve “Şekil 1” çakışacağı için hepsini yeniden numaralayın. Metindeki atıfları da güncelleyin.

**C.5.3 için dikkat:** `database.py` bağlantıyı açarken `PRAGMA foreign_keys = ON` çalıştırmıyor. SQLite bu satır olmadan yabancı anahtar kısıtını uygulamaz; egzersiz\_gecmisi’ne katalogda olmayan bir kod da yazılabilir. Ya bu satırı ekleyip bir test yazın ya da raporda “FK tanımlı ama zorlanmıyor” deyin.

Kaynaklar: İki raporun referans listeleri farklı sırada (\[3\] planlamada OpenPose, analizde mevzuat). Birleşik listede tek numara verip metindeki atıfları buna göre güncelleyin.

## Planlama raporu düzeltmeleri

Planlama raporunda yalnızca kendi içindeki hataları ve kaynaksız iddiaları düzeltin. Sonradan değişen kararları (uyarı biçimi, tablo sayısı) geriye dönük yazmayın: plan o günkü plandır, değişikliği analiz veya tasarım bölümünde “planlamada X öngörülmüştü, Y nedeniyle Z yapıldı” diye anlatın. Hocanın görmek istediği şey de bu izlenebilirlik.

| # | Yer | Sorun | Öneri | Neden dokunuyoruz |
| --- | --- | --- | --- | --- |
| P1 | A.2.1, 1. paragraf | “Günde ortalama 8 saatini ekran karşısında geçirmektedir” kaynaksız; kendi anketinizde 8 saat ve üzeri %16,1, 4 saatten az %43,5 | Kaynak ekleyin ya da kendi verinize dönün: “Anketimize katılan 62 kişinin 35’i (%56,5) günde 4 saatten fazla bilgisayar başındadır \[Analiz, Tablo B.4\]” | Kaynaksız sayı + kendi verinizle çelişki; birleşik raporda iki sayfa arayla yan yana duracaklar |
| P2 | Tablo 8, Tablo 9, Tablo 13 | Aynı hafta üç tabloda farklı evreye düşüyor: Tablo 8’de H3–H4 “Analiz”, Tablo 9’da E ve F (tasarım, poz kestirimi) H3–H4’te, Tablo 13’te “Tasarım ve uygulama” H4–H5 | Tablo 13’ün evre sütununu Tablo 9’daki faaliyetlerden türetin (H3: D + E/F başlangıcı) ya da Tablo 8’deki H3–H4 adını “Analiz; tasarım başlar” yapın | Personel grafiği (Şekil 4) ve Gantt aynı veriden gelmeli; hakem tabloları çapraz okur |
| P3 | Tablo 8 | Hafta aralıkları 8 gün (18–25 Kas, 26 Kas–3 Ara, 4–11 Ara), H7 6 gün | Teslim gününü bir sonraki haftaya almayın; ya 7 günlük aralık verin ya da altına “teslim günleri hafta sonuna dahil edilmiştir” notu düşün | Küçük ama “7 hafta” iddiasıyla tarih aralığı (51 gün) birebir tutmuyor |
| P4 | Tablo 6 | Giyilebilir sensör 1.500–4.000 TL, akıllı koltuk 15.000 TL+ fiyatlarına kaynak yok | Ürün sayfası bağlantısı + erişim tarihi ekleyin veya “Kasım 2026 piyasa taraması, n ürün” diye yöntemi yazın | Sayısal karşılaştırma kaynaksız kalmamalı; ödevde intihal ve doğrulama vurgusu var |
| P5 | Tablo 3 | “Veri gizliliği %100” ölçülebilir değil | “Ağa gönderilen görüntü karesi: 0 (ağ trafiği izlenerek doğrulanacak)” gibi test edilebilir hedefe çevirin | Finaldeki Sonuç tablosunda hedef ile ölçülen değeri yan yana koyacaksınız; %100’ün nasıl ölçüldüğü sorulur |
| P6 | Tablo 11 (PERT), D ve I | a = m = b (σ = 0) yani hiç belirsizlik yok | a ve b’yi gerçekçi verin (ör. 0,25 / 0,75) ya da “rapor şablonu hazır olduğu için süre sabittir” gerekçesini yazın | Sonuç neredeyse değişmez ama gerekçesiz sıfır varyans dikkat çeker |
| P7 | Kapak | Analiz kapağında ders kodu “152116025” var, planlamada yok | Tüm kapakları ve üst bilgileri aynı biçime getirin | Birleşik raporda tutarlılık |
| P8 | Referans \[6\] | Planlamada “Silahtaroğlu, G.; Kul, R. H. (Ed.)”, analizde yalnızca “Silahtaroğlu, G.” | Kitabın künye sayfasına bakıp tek biçimde yazın \[DOĞRULANMADI\] | İki rapor aynı kaynağı farklı yazıyor; hangisinin doğru olduğunu ben teyit edemedim |
| P9 | Anahtar kelimeler | “Sağlıklı yaşam” çok geniş | “Poz kestirimi (pose estimation)”, “MediaPipe”, “KVKK” ekleyin | İsteğe bağlı; içeriği daha iyi tarif eder |

Diğer kaynaklar doğru görünüyor: RULA (Applied Ergonomics 24(2), 91–99), OpenPose (CVPR 2017, 7291–7299), MediaPipe ve BlazePose arXiv numaraları, KVKK (RG 07.04.2016, 29677) ve Ekranlı Araçlar Yönetmeliği (RG 16.04.2013, 28620) bilgilerim ile örtüşüyor.

## Analiz raporu ve sunumu düzeltmeleri

En ciddi iki sorun eksik Gözlem bölümü (A1) ve uyarı biçiminin dört yerde dört farklı yazılması (A5). Geri kalanlar numaralandırma ve eksik bilgi.

| # | Yer | Sorun | Öneri | Neden dokunuyoruz |
| --- | --- | --- | --- | --- |
| A1 | İçindekiler, B.1 giriş, Tablo 1 | İçindekilerde “B.1.4 Gözlem” var, metinde yok; metindeki numaralar (B.1.4 RAD … B.1.7 Olay tabloları) içindekilerle bir kayar. Planlama A.2.2 gözlemi söz vermişti | Gerçek bir gözlem yapın ve yazın (aşağıdaki protokol) ya da içindekilerden çıkarıp “gözlem yerine prototip denemeleri kullanıldı” gerekçesini B.1 girişine ekleyin. Uydurma gözlem verisi yazmayın | Hoca içindekiler ile metni karşılaştırınca ilk göreceği hata; planda söz verilip yapılmayan yöntem |
| A2 | Şekil numaraları | “Şekil 2” ve “Şekil 3” iki kez kullanılmış (anket grafikleri ve VAŞ’ler); B.1.6.1 metni yanlış Şekil 2’ye işaret edebilir | Final raporda bölüm bazlı numara verin (Şekil B.1–B.11) | Çift numara çapraz atıfları bozar |
| A3 | Tablo numaraları | Tablo 4’ten sonra Tablo 6 geliyor, Tablo 5 yok | Yeniden numaralandırın | Eksik tablo, silinmiş içerik izlenimi verir |
| A4 | İG-02, olay tablosu, durum formu 2, Şekil 7 vs B.1.4 | Kalibrasyon bir yerde “10 saniye”, RAD bölümünde “30 kare”. Kod 30 net kare toplıyor, 15 sn içinde toplanamazsa nedenini söyleyip duruyor | Hepsini koda göre yazın: “30 net kare (yaklaşık 1–2 sn); 15 sn içinde toplanamazsa kullanıcı yönlendirilir” | 23 FPS’te 30 kare 10 saniye değil; çalışan yazılım gerçeği gösterir |
| A5 | İG-05, B.1.3 “Tasarıma yansıması”, Tablo 7, B.2.3 | Uyarı biçimi dört yerde farklı: “sesli ve görsel” / “sistem bildirimi + kısa ses, JAD’de bakılacak” / “ekran bildirimi temel kanal” / “ekran ve sesli”. Kodun varsayılanı `both` (ekran + ses) | Tek karar yazın ve dört yerde aynı cümleyi kullanın. Karar için aşağıdaki K2’ye bakın | Anket çoğunluğu (%56,5) yalnız ekran bildirimi istedi; gerekçesiz “ikisi de” varsayılanı sorgulanır |
| A6 | Tablo 7, uyarı gecikmesi | Ekip önerisi 30 sn, görüşme sorusu 15/30/60 sn seçenekleri sunuyor, karar 8 sn; 8’in nereden geldiği yazılmamış | Gerçek gerekçeyi yazın (ör. prototip denemesindeki gözlem); yoksa “8 sn başlangıç değeridir, D.3’teki yanlış alarm testiyle doğrulanmıştır” deyip testte ölçün | Verilen seçeneklerin hiçbirinde olmayan bir sayı seçilmiş |
| A7 | B.1.1 Görüşme bulguları | Kaç kişiyle, ne zaman, kimlerle görüşüldüğü yok; bulgular üç madde. Anket öğrenci ağırlıklı olduğu için masa başı çalışanlarla görüşme planlanmıştı | n, tarih ve profil (öğrenci/çalışan) tablosu ekleyin; çalışan görüşmesi yapıldıysa bulgusunu yazın, yapılmadıysa sınırlılıklara taşıyın | “Bulgular çalışanlar için görüşmeyle doğrulanacak” vaadinin karşılığı yok |
| A8 | Tablo 7 başlığı | “Karar verilecek konular” ama tablo alınmış kararları gösteriyor | “JAD oturumlarında alınan kararlar” | Başlık içerikle uyuşmalı |
| A9 | Tablo 10 | “Son değiştirilme 09.12.2026” ama Tablo 11’de sürüm 1.0 tarihi 11.12.2026 | 11.12.2026 yapın; finalde yeni sürüm satırı ekleyin (2.0, final) | Küçük tarih tutarsızlığı |
| A10 | Tablo 12 Onaylar | Tarih sütunu boş | Doldurun ya da “ıslak imza için boş bırakılmıştır” yazın | Boş hücre eksik iş gibi okunur |
| A11 | Tablo 13 (İG listesi) | Kodda olan ama İG’de olmayanlar: sabit duruş hatırlatması (20 dk), uyarı tekrar aralığı (60 sn), gizli önizleme, haftalık rapor, tema | İG-13…İG-17 olarak ekleyin; finalde izlenebilirlik matrisi bunları gösterir | Gereksinimi olmayan özellik “kapsam kayması” diye okunur |
| A12 | Tablo 14 (veri depoları) | Analizde 4 tablo; kodda 6 (kvkk\_onay ve ayarlar ayrı). durus\_loglari’nda “ihlal süresi” yok, üç gösterge değeri ve uyari\_gonderildi var; egzersiz\_gecmisi yalnız tamamlananları tutuyor | Analizi değiştirmeyin; C.5’te gerçek şemayı verip “analizdeki VT1 iki tabloya bölündü, çünkü …” diye açıklayın | Analiz-tasarım farkı normaldir; açıklanmayan fark değildir |
| A13 | Anket verisi ve repo | Repodaki anket betikleri 24 yanıtlık pilotu (veriler.pdf, anket\_ozet\_24.json) işliyor; raporun 62 yanıtlık rakamlarını üreten veri ve adım repoda yok. `config.py` yorumu (“%83,3”) de pilottan kalma | Form kişisel bilgi toplamadığı için 62 yanıtın CSV dışa aktarımını (zaman damgası sütunu çıkarılmış) `anket_analiz/data/` altına koyun, `update_all.py` ile grafikleri yeniden üretin, rapora komutu yazın | Tabloyu üreten veri teslimde olmalı; hoca bir rakamı sorarsa tek komutla gösterirsiniz |
| A14 | Analiz sunumu | Slayt 19 ve 20 aynı (“14 olay, 8 işlemin her biri için form” iki kez). README “14 slayt otomatik üretilir” diyor, teslim edilen sunum 26 slayt | Finalde tekrarı atın; README’yi teslim edilen sunuma göre güncelleyin | Final sunumu bu sunumun üzerine kuruluyor |

**Gözlem protokolü (A1 için, gerçek veri):** 3–5 gönüllü, her biri 30 dakikalık normal çalışma. Gözlemci her dakika bir satır doldurur: dakika, duruş (dik / öne eğik / ekrana yakın / yana kaykık), kişi duruşunu kendiliğinden düzeltti mi. Sonuç tablosu: kişi başına bozuk duruşta geçen dakika ve kendiliğinden düzeltme sayısı. Bu tablo aynı zamanda D.3’teki doğruluk testinin referans etiketi olur. Kayıt: yalnız not, video yok.

## Kod ile rapor arasındaki uyumsuzluklar

Önce K1–K6’yı karara bağlayın: her biri ya küçük bir kod değişikliği ya da raporda bir cümle. Final raporun izlenebilirlik matrisi bu kararlar olmadan yazılamaz. Kodu değiştirirseniz ilgili testi de ekleyin ve `pytest`’i yeniden koşun.

| # | Konu | Raporlar ne diyor | Kod ne yapıyor | Önerim | Neden |
| --- | --- | --- | --- | --- | --- |
| K1 | Rıza onay kutusu | Rıza “açık” ve okunabilir olmalı (İG-01, KVKK) | `consent_dialog.py`’deki QCheckBox metni sarılmıyor; varsayılan 540 piksel genişlikte cümle “…yerel olarak işlenme” diye kesiliyor, “açık rıza veriyorum” görünmüyor (demo ekran görüntüsünde görüldü) | Boş metinli onay kutusu + yanında `setWordWrap(True)` olan bir QLabel kullanın; Windows’ta da kontrol edin | Rıza cümlesinin tamamı görünmeden alınan onay, raporun KVKK iddiasını zayıflatır; sunumda bu ekranı göstereceksiniz |
| K2 | Varsayılan uyarı biçimi | Dört farklı ifade (A5) | `alert_mode = "both"` (ekran + ses) | Varsayılanı `visual` yapın, sesi ayarlardan açılabilir bırakın; gerekçe: anketin %56,5’i yalnız ekran bildirimi istedi. Ya da `both` kalır ve JAD gerekçesi yazılır | Hangisini seçerseniz seçin, rapor ile kod aynı şeyi söylemeli |
| K3 | Rıza verilmezse (İG-12) | Kamerasız mola hatırlatıcısı çalışır | Yok. “Reddet ve Çık” düğmesi yalnız pencereyi kapatıyor, uygulamadan çıkmıyor; rıza ilk açılışta değil ilk “Kamerayı Başlat”ta soruluyor | Ya basit bir QTimer ile 20 dakikalık hatırlatıcı ekleyin (küçük iş), ya da İG-12’yi “gelecek çalışma”ya taşıyın. Düğme adını “Reddet” yapın | Anketin %46,8’i “kararsız”: kamerasız mod benimsemeyi doğrudan ilgilendiriyor. Adıyla çalışmayan düğme kullanıcı testinde hemen fark edilir |
| K4 | Raporu dosyaya aktarma | Durum formu 7 ve B.2.3: kullanıcı raporu dosya olarak dışa aktarabilir | Yok | CSV dışa aktarma düğmesi ekleyin ya da bu cümleyi kapsam dışı olarak belirtin | Yazılıp yapılmayan özellik |
| K5 | Tepside izleme durumu | B.1.3: “izlemenin açık olup olmadığı sistem tepsisi simgesinde her an gösterilecektir” | Tepsi simgesi ve ipucu değişmiyor; menüde yalnız “Başlat / Duraklat” var | `tray.setToolTip("İzleme açık" / "İzleme kapalı")` ekleyin (birkaç satır) | Gizlilik kaygısına verilen somut sözlerden biri |
| K6 | Günlük ortalama skor | “Dakikalık duruş skoru” | Her 60 sn’de tek karenin anlık skoru kaydediliyor (dakikanın ortalaması değil). Uyarı anında ek kayıt atılıyor ve `ortalama_skor` kayıtların ağırlıksız ortalaması; bu yüzden uyarı anları ortalamada fazla temsil ediliyor. Süre ve yüzde hesapları ise zamana göre ağırlıklı (doğru) | Ya aralık boyunca skorların ortalamasını kaydedin ya da ortalamayı da süreyle ağırlıklandırın; raporda “örnekleme” olduğunu yazın | Metodolojik zayıflık: 50 sn kambur oturup örnek anında düzelen kullanıcı iyi görünür; tersine uyarı kayıtları ortalamayı aşağı çeker |
| K7 | Eşikler | Raporlarda sayı yok | %15 burun-omuz düşüşü, %14 omuz genişliği artışı, 7° omuz eğimi | C.1’de verin, nasıl seçildiğini dürüstçe yazın (prototip denemesiyle ayar). D.3’teki doğruluk testi bunları sınar | Sistemin asıl kararı bu üç sayı; gerekçesiz kalamaz |
| K8 | Ağ kullanımı | “Ağ bağlantısı gerektirmez” | Egzersiz kartlarındaki “Video” düğmesi tarayıcıda YouTube açıyor | C.1’de istisnayı açıkça yazın (README’deki gerekçe iyi: duruş verisi bu adımdan etkilenmez) | Gizlilik iddiasının sınırı net olmalı |
| K9 | Veri tabanı | 4 tablo (A12) | 6 tablo + 2 indeks; egzersiz önerisi kaydedilmiyor, yalnız tamamlama | C.5’te gerçek şema ve farkın gerekçesi | Analiz → tasarım değişimi açıklanmalı |
| K10 | Platform | Windows 10/11 ve Ubuntu 22.04, Python 3.10 | macOS paketi de var; README Python 3.10–3.12 diyor | D.4’te hangi platformda gerçekten test edildiğini yazın; test edilmeyeni “paketlenir, test edilmedi” diye belirtin | Test edilmemiş platform “destekleniyor” yazılmamalı |

Kodda iyi olan ve tasarım bölümünde mutlaka anlatılması gerekenler: burun-omuz mesafesinin omuz genişliği oranına bölünmesi (ekrana yaklaşma öne eğilmeyi gizlemesin diye), 16:9 görüntüde açı için en-boy oranı düzeltmesi (düzeltilmese 4° eğim 7° ölçülüyor), kalibrasyonda ortalama yerine medyan, kameranın ayrı thread’de çalışması ve kullanıcı verisinin işletim sistemi kullanıcı klasöründe tutulması.

## Eklenmesi gerekenler: tasarım, test ve ölçüm

Finalin ağırlığı “çalışıyor” demek değil, “hedefi tuttuğunu ölçtük” demek. Planlamada üç hedef verdiniz (0 görüntü dışarı, 0 TL, 1 sn altı gecikme) ve analizde kabulün düşük olduğunu buldunuz (kamera uygulamasını kullanma isteği ortalama 2,42 / 5). Test bölümü bu dördüne cevap vermeli.

### C. Tasarım bölümü için kodda hazır malzeme

- Mimari: `src/` altında görüntü alma (`pose_detector.py`), ölçüm ve karar (`posture_metrics.py`), veri (`database.py`), bildirim (`notifier.py`), egzersiz kataloğu (`exercises.py`), yapılandırma (`config.py`) ve `ui/` paketi. Bunu katmanlı bir modül şeması olarak çizin; analizdeki 8 işlemle eşleştirin.
- Veri tabanı: 6 tablonun ER şeması ve veri sözlüğü `database.py` içindeki `CREATE TABLE` komutlarından birebir çıkar.
- Algoritma: üç gösterge, skor cezası (en fazla 45 + 35 + 30 puan), 8 sn tolerans, 60 sn bekleme, 20 dk sabit duruş sayacı. Bunu bir durum diyagramı (Normal → İhlal sayacı → Uyarı → Bekleme) olarak verin.
- Arayüz: üç sayfa (Canlı İzleme, Egzersiz Rehberi, Günlük Rapor ve Gizlilik) + rıza penceresi + sistem tepsisi. Ekran görüntüleri `--demo` moduyla alınabilir.

### C.3 Test tasarımı (sonuçlar D.3’e)

| Test | Ne ölçülür | Nasıl | Raporlanacak |
| --- | --- | --- | --- |
| Birim testleri | Modüllerin doğruluğu | `pytest -v` kendi Windows makinenizde | Geçen / atlanan sayısı, Python ve işletim sistemi sürümü, test dosyası başına test sayısı |
| İşlevsel senaryolar | Her İG karşılanıyor mu | İG başına bir senaryo (adım, beklenen, gözlenen, Geçti/Kaldı); örn. rıza reddi, kalibrasyonun 15 sn’de zaman aşımı, 8 sn tolerans, 60 sn tekrar, veri silme | İzlenebilirlik matrisi: İG → modül → test → sonuç |
| Performans | FPS, duruş değişiminden ekrana yansıma süresi, CPU %, RAM | En az 2–3 farklı dizüstü, her biri 5 dk gerçek kamera; makine özellikleri yazılır | Makine başına ortalama ± std; hedef < 1 sn ile karşılaştırma `[ÖLÇÜLECEK]` |
| Doğruluk | Sistem bozuk duruşu doğru yakalıyor mu | Aşağıdaki etiketli protokol | Sınıf başına karmaşıklık matrisi, duyarlılık ve kesinlik; saatte yanlış alarm `[ÖLÇÜLECEK]` |
| Gizlilik | Görüntü dışarı çıkıyor mu | 10 dk izleme sırasında Windows Kaynak İzleyicisi → Ağ sekmesinde uygulamanın bağlantıları; `ergonomi.db` şemasında görüntü alanı olmadığı | Açılan bağlantı sayısı (hedef 0), ekran görüntüsü `[ÖLÇÜLECEK]` |
| Kullanıcı kabulü | Kullanılabilirlik ve kullanma isteği | 5–10 kişi en az yarım gün kullanır; ardından SUS anketi \[Brooke, 1996\] ve anketteki 10. sorunun aynısı | SUS ortalaması; kullanma isteğinin anketle (2,42) yan yana karşılaştırılması `[ÖLÇÜLECEK]` |

**Doğruluk protokolü.** En az 5 kişi; mümkünse eşikleri ayarlarken denediğiniz kişilerden farklı olsun. Eşikler ekip üzerinde ayarlandıysa aynı kişilerde ölçülen doğruluk iyimser çıkar; bunu sınırlılık olarak yazın. Her kişi kalibrasyondan sonra dört duruşu (dik, öne eğik, ekrana yakın, yana kaykık) üçer kez 15 saniye tutar; sıra kişiden kişiye karıştırılır. Gözlemci her denemenin gerçek etiketini, uygulama da `ihlal_turu`’nu kaydeder. Ayrıca 30 dakikalık normal çalışmada gelen uyarılar gözlemcinin notuyla karşılaştırılıp saatlik yanlış alarm hesaplanır. Bunu normal, loş ve arkadan pencere ışığı koşullarında tekrarlayın; analizde arka ışıkta sapma görmüştünüz.

Küçük örneklemle (5–10 kişi) sonuçları betimsel verin; “%X doğruluk” yerine “5 kişide 60 denemenin 52’si doğru” gibi sayımlarla yazın. Offline ölçülen doğruluk, gerçek kullanımda ağrıyı azalttığını göstermez; bu sınırı Sonuç’ta yazın.

### Diğer eklemeler

- **Sınırlılıklar** (E veya Sonuç): öğrenci ağırlıklı anket, ekip üzerinde ayarlanan eşikler, ön cephe ölçümünün omurga açısı vermemesi, tek karelik örnekleme (K6), tanı aracı olmaması.
- **Sonuç tablosu:** planlama Tablo 3’teki her hedef için “hedef / ölçülen / karşılandı mı”.
- **Yapay zekâ kullanım beyanı:** Ödev intihal kontrolünden geçecek. Raporda, kodda veya sunumda yapay zekâ desteği kullandıysanız (bu rehber dahil) hangi aşamada ve ne için kullandığınızı Ekler’de kısa bir paragrafla beyan edin; dersin politikasını hocaya sorun. Yazdığım metinler taslaktır, doğrulama sizin sorumluluğunuzdadır.
- **Kaynak:** SUS için Brooke, J. “SUS: A ‘quick and dirty’ usability scale”, Usability Evaluation in Industry, 1996 \[künye ayrıntıları DOĞRULANMADI, kitaptan teyit edin\].

## Teslim kontrol listesi ve iş bölümü

İş bölümü planlama Tablo 14’teki ekiplere göre; tarihler 31 Aralık teslimine göre geriye doğru kuruldu ve son günü tampon bırakıyor.

Ödevin adı “Tasarım & Final (Proje) Yükleme”: tasarım evresi ayrıca teslim edilmiyor, final raporun içinde yer alıyor. Bu yüzden C. Tasarım bölümü eksiksiz olmalı. Yönergedeki “FinalRaporIcerik v2.3 tümü” ifadesi o belgedeki bütün başlıkların raporda bulunmasını istiyor; belge büyük ihtimalle bu ödevin yayımlandığı ders sayfasında, oradan indirip başlıkları iskeletle karşılaştırın. Rar yüklendikten sonra sağ üstte “Gönderildi!” yazısını görmeden sayfadan çıkmayın. Düzeltme gerekirse “Ödevi Yeniden Gönder” ile yeniden yüklenebilir; her yükleme ayrı zaman damgasıyla görünür.

**20–22 Aralık — kararlar ve kod**

- [ ] K1–K6 için karar toplantısı; kararları `r``epoda docs/kararlar.md dosyasına` yazın (Grup koordinatörü)
- [ ] K1 rıza metni, K2 varsayılan uyarı, K3 düğme adı / mola modu, K5 tepsi ipucu + testleri (Arayüz ve UX ekibi)
- [ ] K6 kayıt ortalaması düzeltmesi + test; K7 eşiklerin gerekçesini yazın (Görüntü işleme ekibi)
- [ ] 62 yanıtlık anket CSV’si repoya, grafikler `update_all.py` ile yeniden (Analiz ve test ekibi)

**22–26 Aralık — ölçüm**

- [ ] Performans ölçümü, 2–3 dizüstü (Görüntü işleme ekibi)
- [ ] Doğruluk protokolü, en az 5 kişi, üç ışık koşulu (Görüntü işleme + Analiz ve test)
- [ ] Gözlem (A1) ve kullanıcı kabul testi + SUS (Analiz ve test ekibi)
- [ ] Gizlilik doğrulaması ekran görüntüsü (Arayüz ve UX ekibi)

**26–29 Aralık — yazım**

- [ ] A ve B düzeltmeleri (P1–P9, A1–A14)
- [ ] C Tasarım, D Uygulama, E Destek, Sonuç, Ekler
- [ ] İzlenebilirlik matrisi, birleşik kaynak listesi, bölüm bazlı şekil/tablo numaraları
- [ ] Sunumdaki `[ÖLÇÜLECEK]` alanlarını doldurun

**30 Aralık — paket**

- [ ] `GRUP_13_FINAL_RAPOR.pdf` (Word/Docs’tan PDF; içindekiler güncel)
- [ ] `GRUP_13_FINAL_SUNUM.pptx` (ve güvenlik için PDF kopyası)
- [ ] `Kod/` klasörü: `src/`, `tests/`, `anket_analiz/`, `scripts/`, `assets/`, `README.md`, `requirements.txt`, `pytest.ini`, `ergonomi_asistani.spec`. Hariç: `.venv*`, `build/`, `dist/`, `__pycache__/`, `.git/`, kişisel veri içeren `.db` dosyaları
- [ ] Temiz bir klasöre açıp README’deki komutlarla `pytest` ve `--demo` koşusunu bir kez daha deneyin
- [ ] `GRUP_13_FINAL.rar` oluşturun. 7-Zip .rar **oluşturamaz** (yalnız açar); WinRAR kullanın. Dosya adlarında Türkçe karakter kullanmayın: GitHub zip’inde “Yapay Zekâ … Analiz Fazı.pptx” adı `Zek#U00e2 … Faz#U0131` olarak bozulmuş geliyor
- [ ] Rar’ı başka bir bilgisayarda açıp üç parçanın da açıldığını kontrol edin

**31 Aralık — tampon ve teslim**

- [ ] Ödevi Gönder → Dosya Yükleme → rar; sağ üstte “Gönderildi!” yazısını görün
