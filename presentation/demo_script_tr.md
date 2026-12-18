# Canlı demo senaryosu (12–15 dakika)

Demir için. Bütün sayılar simülasyondan (SUMO dijital ikizi `izmir_twin_v1`); gerçek bir trafik
ışığına hiçbir komut gitmez. Sayıların kaynağı: `ai/reports/results_v1.0/REPORT.md`.

**Başlatma (sunumdan 30 dk önce):**

```bash
make demo          # tarayıcı: http://localhost:3000, giriş: .env içindeki AUTH_USERS (admin)
make demo-check    # backend, dashboard, AI kontrolcüsü (dqn), demo verisi: hepsi OK olmalı
```

**Canlı kamera yok:** Sunucu kuralları gereği canlı kamera yalnızca hafta içi 09:00–17:00
arasında açılabilir. Sunum cumartesi ise canlı kamera **kapalı** kalır; "Camera → twin"
bölümünde kayıtlı oturum (18 Aralık 12:00, 11 dk; sunucu koruması bağlantı hatasında oturumu
durdurdu) gösterilir.

## Akış, dakika dakika

| Süre | Ne yapılır (tıkla) | Ne söylenir | Seyirci ne görür |
|---|---|---|---|
| 0:00–1:00 | **Overview** sekmesi açık | "Alsancak–Konak arasındaki 24 sinyalli kavşağı yöneten bir yapay zekâ ve ambulans için yeşil koridor. Her şey simülasyonda; gerçek ışığa dokunmuyoruz." | 5 adım: algıla → dijital ikiz → karar → güvenlik → uygula |
| 1:00–2:00 | Aşağı kaydır: "What is real and what is simulated" tablosu | "Yol ağı OpenStreetMap'ten gerçek, trafik IZUM sayımlarından, sinyal planları Webster ile tahmin. Kamera sadece gözlem." | Gerçek / simülasyon tablosu |
| 2:00–3:30 | **Live control** sekmesi | "Şu an DQN çalışıyor. 6 pilot kavşak çevrimiçi." | Durum satırı: "DQN (AI) · … · demand: IZUM profile"; 6/6 çevrimiçi |
| 3:30–4:30 | Controller: **Fixed-time**'a tıkla, sonra tekrar **DQN** | "Kontrolcü bir faz sınırında değişiyor; sarı ya da tüm-kırmızı ortasında asla değişmez. Güvenlik katmanı her komutu kontrol ediyor." | Birkaç saniye sonra "applied"; olay günlüğünde değişiklik |
| 4:30–6:30 | **Send ambulance** | "Ambulans imzalı bir V2I isteği gönderiyor. Rotasındaki ışıklar sırayla yeşile dönüyor, geçince normale dönüyor." | ETA geri sayımı; haritada ışıklar sırayla yeşil; olay günlüğü `preemption_started` |
| 6:30–8:00 | **Before / after** sekmesi, Play | "Aynı trafik, aynı tohum: solda bugünkü sabit zamanlama, sağda DQN. Kırmızı noktalar duran araçlar." | Sabit: ortalama ~37 duran araç, 31,8 km/h; DQN: ~32, 33,3 km/h (tek tohum, 5 dakikalık pencere) |
| 8:00–9:30 | **Green wave** sekmesi | "Ambulansın yolculuğu: mavi çizgi yeşil dalga ile, gri çizgi onsuz. Bu tek koşuda 540 s yerine 438 s." | Zaman–mesafe diyagramı, %19 daha kısa |
| 9:30–11:00 | **Camera → twin** sekmesi | "Tekel kamerasındaki araçları sayıyoruz; bu sayılar sadece simülasyona kaç araç gireceğini belirliyor, asla ışığı değil." | Talep kaynağı rozeti (IZUM profili / kayıtlı kamera), kamera şeritleri → simülasyon girişleri |
| 11:00–13:30 | **Results** sekmesi | Sonuç kartı: "1 hedef tuttu, 5'i kısmen, 2'si arkadaşlarımızda devam ediyor." Sonra sabah zirvesi sayıları | Scorecard, %95 güven aralıkları |
| 13:30–15:00 | Slayta dön: sınırlar ve sonraki adımlar | "Dürüst sonuç: yön doğru ve istatistiksel olarak net, ama hedeflerden uzak. Neden: model gerçek trafiğin bir kısmını taşıyabiliyor." | Sınırlar, Ayça ve Tolga'nın bölümleri |

## Beklenen sayılar (ezber için)

| Konu | Sayı | Not |
|---|---|---|
| Sabah zirvesi, bekleme | DQN −%12,4 (p 0,004), IPPO −%15,5 | hedef −%35,3 → kısmen |
| Sabah zirvesi, seyahat süresi | DQN −%3,6 (5,73 → 5,51 dk / 3 km) | hedef −%30,6 → kısmen |
| Sabah zirvesi, CO₂ | DQN −%2,3 (333 → 326 g/km) | hedef −%20 → kısmen |
| Akşam zirvesi | anlamlı fark yok (DQN +%5,1, p 0,56) | açıkça söyle |
| Yeşil dalga (10 tohum) | normal talep −%19,8 (430 → 345 s), ×1,5 talep −%23,2 | hedef ≥ %50 → tutmadı; boş yol tavanı %34 |
| Yeşil dalga (demodaki tek koşu) | 540 → 438 s | tek koşu, genelleme değil |
| Güvenlik | 400 koşuda 0 ihlal | yeşil 10–60 s, sarı 3 s, tüm-kırmızı 1 s |
| Ambulans tespiti | AP50 0,85, recall 0,80 (açık görüntüler) | itfaiye için veri yok |
| Kenar gecikmesi | p95 15,7 ms (dizüstü) | Jetson ölçülemedi |
| Dijital ikiz | IZUM sayımlarının yaklaşık ¼–½'ü | GEH < 5 tutmadı |

## Bir şey bozulursa

| Belirti | Yapılacak |
|---|---|
| Dashboard açılmıyor / "Disconnected" | `make demo-check`. Olmazsa **Before / after**, **Green wave** ve **Results** sekmeleri dosyadan çalışır; onlarla devam et |
| Kontrolcü değişmiyor | Bir faz sınırını bekle (en çok ~60 s). Durum satırında "pending" görünür; bu normal |
| Ambulans görünmüyor | Bir kez daha "Send ambulance"; yine olmazsa Green wave sekmesindeki kayıtlı koşuyu göster |
| DQN yerine Webster çalışıyor | Checkpoint yok demektir (`make checkpoints`). Sunumda "güvenli geri dönüş: model yoksa Webster" diye anlat |
| Bilgisayar yavaş | Hız ×1'de kal; Before/after oynatmasını ×4 yap |
| Hiçbir şey çalışmıyor | `presentation/video/*.gif` ve `presentation/figures/` ile slaytlardan devam et |

## Olası hoca soruları ve kısa, dürüst cevaplar

**"Bu ağ gerçek mi, yoksa bir yer tutucu mu?"**
Ağ OpenStreetMap'ten gerçek: Alsancak–Konak arası 24 sinyalli kavşak. Trafik IZUM sayımlarıyla
kalibre edildi. Ama ikiz, kilitlenmeden sayılan trafiğin ancak yaklaşık dörtte biri ile yarısını
taşıyabiliyor (birleşim kapasitesi). Sinyal planları da tahmin (Webster), belediyenin gerçek
planları değil. Bu yüzden sonuçları modelde göreli sonuçlar olarak sunuyoruz.

**"Ambulans hedefi %50 idi, neden tutmadı?"**
En iyi varyant normal talepte %19,8, yoğun talepte %23,2. Varyantları eğitim tohumlarında seçtik,
ayrı test tohumlarında ölçtük; denediğimiz her şeyi raporda gösterdik, başarısız olanlar dahil.
Tavanı da ölçtük: neredeyse boş bir yolda, bütün ışıklar yeşilken bile ambulans 284 s'ye
ihtiyaç duyuyor (normal trafikte yeşil dalga olmadan 430 s). Yani bu rotada, bu hız
sınırlarıyla, ışıklar ne yaparsa yapsın normal talepte en fazla %34 kazanılabilir; %50 fiziksel
olarak mümkün değil. Biz bu %34'ün yarısından fazlasını alıyoruz. Yoğun talepte tavan %62.

**"Tek kamera ile ne yapılabilir?"**
Bir kavşağın iki girişi. Kamera sadece simülasyona kaç araç gireceğini ayarlıyor; ağın geri
kalanı IZUM profilinde kalıyor. Kalibrasyonun kalitesi her 5 dakikalık dilim için GEH ile
ölçülüyor. 18 Aralık öğle oturumunda: Ziya Gökalp bağlantısında 9 dilimin 7'sinde GEH < 5,
Talatpaşa'da 0/9, çünkü IZUM profili orada zaten saatte ~980 araç taşıyor, kamera 344 saydı;
kamera araç ekleyebilir, çıkaramaz. Bu senaryoda DQN beklemeyi sabit zamanlamaya göre %5,5
azaltıyor (p 0,037). Daha fazla kamera, daha fazla giriş demek.

**"Ambulansı kamerada tanıyabiliyor musunuz?"**
Açık veri kümesindeki görüntülerde evet: AP50 0,85. İzmir görüntülerinde henüz test edilmedi,
itfaiye aracı için de eğitim verisi yok. Kamera bir ambulans görürse sadece günlüğe yazılıyor;
yeşil dalgayı asla kamera değil, imzalı V2I isteği başlatıyor.

**"Belediyenin kamera sunucusunu yormuyor musunuz? Etik mi?"**
Halka açık yayın. Tek bağlantı, yalnızca hafta içi 09:00–17:00, toplam en çok 120 dakika,
oturum başına en çok 45 dakika. 403/429 ya da beklenmeyen bir kopmada hemen duruyoruz. Görüntü,
kare ya da URL kaydetmiyoruz; dışarı sadece sayılar çıkıyor.

**"Güvenlik nasıl garanti?"**
Her sinyal değişikliği faz makinesinden geçiyor: yeşil en az 10 en çok 60 s, sarı 3 s, tüm-kırmızı
1 s, çakışan yeşil asla. 400 değerlendirme koşusunda 0 ihlal. Ağ koparsa yerel Webster'a dönüyor.
Gerçek donanımda kilitleme (interlock) ve watchdog yetkili; o kısım Tolga'da.

**"Neden DQN, neden IPPO değil?"**
Demo için DQN'i değerlendirmeden önce seçtik. Sabah zirvesinde IPPO biraz daha iyi (−%15,5'e
−%12,4), ama aradaki fark güven aralıklarının içinde.

**"Analiz ve maliyet nerede?"**
Kuyruk modelleri, sahadan Webster ve CAPEX/OPEX Ayça'da devam ediyor; arıza güvenliği (< 35 ms)
Tolga'nın donanımında ölçülecek. Sonuç kartında "pending" olarak görünüyorlar.

## Kontrol listesi

**Gece önce:**

- [ ] `git pull`, sonra `make demo` bir kez baştan sona çalıştı (ilk derleme birkaç dakika)
- [ ] `make demo-check` her satırda OK
- [ ] Her sekmeyi bir kez tıkla; Results sekmesinde sonuç kartı görünüyor
- [ ] `make presentation` çalıştı; `presentation/video/*.gif` var (yedek)
- [ ] Dizüstü şarjda; uyku kapalı (`caffeinate -d` ya da Ayarlar)
- [ ] Projektör çözünürlüğü 1280×720 ile denendi (açık ve koyu tema)

**30 dakika önce:**

- [ ] Docker Desktop açık; `make demo`, sonra `make demo-check`
- [ ] Tarayıcıda giriş yapıldı (admin); dil ve tema seçildi
- [ ] Bildirimler kapalı, diğer uygulamalar kapalı
- [ ] Yedek: `presentation/figures/` ve GIF'ler ayrı bir pencerede açık
- [ ] Sunumdan sonra: `make demo-stop`
