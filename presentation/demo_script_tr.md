# Canlı demo senaryosu (12–15 dakika)

Demir için. Bütün sayılar simülasyondan (SUMO dijital ikizi `izmir_twin_v2`); gerçek bir trafik
ışığına hiçbir komut gitmez. Sayıların kaynağı: `ai/reports/results_v2.0/REPORT.md`.

**Başlatma (sunumdan 30 dk önce):**

```bash
make demo          # tarayıcı: http://localhost:3000, giriş: .env içindeki AUTH_USERS (admin)
make demo-check    # ısınmayı bekler (en çok 3 dk); her satır "ok" olmalı
```

**Canlı kamera yok:** Belediye sunucusunun kuralları gereği kamera yalnızca hafta içi 09:00–17:00
arasında açılır. "Camera → twin" sekmesi kayıtlı oturumu gösterir.

## Akış, dakika dakika

| Süre | Ne yapılır (tıkla) | Ne söylenir | Seyirci ne görür |
|---|---|---|---|
| 0:00–1:30 | **Overview** | "Soru şu: akşam aşırı yükünde Alsancak neden kilitleniyor ve ne yapılabilir? Her şey simülasyonda." | Sorun → teşhis → denenen seçenekler → öneri → saha planı |
| 1:30–3:00 | **Before / after**, Play | "Aynı trafik, aynı tohum. Solda bugünkü uzun çevrimli planlar (varsayım), sağda önerilen paket. Kırmızı noktalar duran araçlar." | İki harita yan yana, toplam gecikme sayacı |
| 3:00–5:00 | **Live control**, **Shadow baseline**'ı işaretle, hız ×4 | "Şimdi aynı anda iki simülasyon çalışıyor: bizim strateji ve bugünkü planlar, aynı trafikle. İkisi de önce ısınıyor." | "Saved so far" tablosu dolmaya başlar (iki sütun da simülasyon) |
| 5:00–6:30 | Strateji **B1 Optimised fixed**, sonra tekrar **S1 Max-pressure** | "Her ışık kendi fazının sonunda değişir; sarı ve tüm-kırmızı hiç kesilmez. Tablo her değişimde sıfırdan başlar, yani kimse öncekinin kazancını üstlenmez." | Durum satırında yeni strateji, olay günlüğünde değişiklik |
| 6:30–8:00 | **Incident**: sokak ve şerit seç, **Block lane** | "Bir şerit kapandı; iki simülasyonda da aynı anda." | Haritada hizmet düzeyi harfleri, uyarı |
| 8:00–9:30 | **Send ambulance** | "Ambulans imzalı bir V2I isteği gönderir. Işıklar sırayla yeşile döner, önce önündeki kuyruk boşaltılır." | ETA geri sayımı, rotadaki ışıklar |
| 9:30–10:30 | **Congestion** | "Ağda kritik eşik 2.150 araç: üstünde sokaklar birbirini tıkar. Burada kuyruğun nedeni de yazar: ışık mı, arkadaki dolu sokak mı?" | MFD, darboğaz tablosu, hizmet düzeyi |
| 10:30–11:30 | **Green wave** | "Tek bir kayıtlı koşu: yeşil dalga ile 283 s, onsuz 584 s. Genel sonuç 12 tohumdan: akşam aşırı yükünde yolculuk 583 s yerine 318 s, yani %45 daha kısa." | Zaman–mesafe diyagramı |
| 11:30–13:30 | **Results** | "Güvenlik ihlali 0, bu hedef tuttu. Yolculuk süresi, CO₂ ve ambulans doğru yönde ama hedefin altında. Kavşaklardaki bekleme ise S1 ile arttı, yani tutmadı. Tutmayan hedefleri de gösteriyoruz." | Sonuç kartı, %95 güven aralıkları, seçenekler tablosu |
| 13:30–14:00 | **System performance** | "Bu sayılar şu an bu bilgisayarda ölçülüyor." | Gecikme, mesaj hızı |
| 14:00–15:00 | Slayta dön | "Işıklar kapasite yaratmaz; var olanı daha iyi dağıtır. Sıradaki adım sahada ölçüm." | Sınırlar, saha planı |

## Beklenen sayılar (ezber için)

Akşam aşırı yükü (normal akşamın yaklaşık üçte bir üzeri) ve sabah zirvesi, 12 test tohumu. Değişimler bugünkü planlara (varsayım) göredir.

| | Akşam (aşırı yük) | Sabah |
|---|---|---|
| B1, yeniden ayarlanan sabit planlar: toplam gecikme | −%18 | −%9 |
| S1, max-pressure: toplam gecikme | −%24 | −%10 |
| S1, B1'e göre | −%7 | belirgin fark yok |
| B1 + sokak düzenlemeleri | −%27 | −%25 |
| S1 + sokak düzenlemeleri | −%32 | −%31 |
| Ambulans, yeşil dalga (bugünkü planlarla) | −%45 | −%45 |

Güvenlik ihlali: 1.872 koşuda 0.

## Bir şey bozulursa

| Belirti | Yapılacak |
|---|---|
| Dashboard açılmıyor / "Disconnected" | `make demo-check`. Olmazsa **Before / after**, **Green wave** ve **Results** dosyadan çalışır; onlarla devam et |
| Canlı sayılar boş | Isınma sürüyor (senaryo, sıfırlama ya da shadow açıldıktan sonra); 1–3 dk bekle |
| Shadow kapandı | Canlı simülasyon devam eder; kutuyu yeniden işaretle (simülasyon baştan başlar) |
| Strateji yerine Webster çalışıyor | Öğrenilmiş modelin dosyası yok (`make checkpoints`). "Güvenli geri dönüş" diye anlat |
| Ambulans görünmüyor | Bir kez daha "Send ambulance"; olmazsa Green wave sekmesi |
| Bilgisayar yavaş | Shadow'u kapat, hız ×1 |
| Hiçbir şey çalışmıyor | `presentation/video/*.mp4` ve `presentation/figures/` |

## Olası hoca soruları ve kısa, dürüst cevaplar

**"Bu ağ gerçek mi?"**
Sokaklar OpenStreetMap'ten, 38 ışık. Talep kısılmadı: sabah sayımlarının %100'ü; akşam için ayrı
sayım yok, sabah sayımları günlük profille ölçeklendi. Doğrulama her hedefi tutmuyor: GEH < 5 olan
zaman dilimi oranı sabah %38, akşam %0 (hedef %85). Ağın ortalama hızı beklenen aralıkta, ama
gözlenen üç noktasal hızdan biri çok sapıyor. Bu yüzden stratejileri aynı ikizde karşılaştırıyoruz;
"İzmir'de şu kadar dakika kazanılır" demiyoruz. Bugünkü sinyal planları da varsayım; gerçek
planları belediyeden istiyoruz.

**"Neden yapay zekâ değil de kural tabanlı bir yöntem öneriyorsunuz?"**
Çünkü burada daha iyi çıktı. Öğrenen yöntemler iki zirvede de yeniden ayarlanmış sabit planlardan kötüydü: en
iyisi akşam %16, sabah %31 daha fazla gecikme verdi. Max-pressure'ı açıklamak ve denetlemek de daha kolay.
Bu, öğrenen yöntemler hiçbir yerde işe yaramaz demek değil; bu ağda ve bu eğitimle kazanmadılar.

**"Yan sokaklar ne oluyor?"**
S1 ile uzuyor. En kötü yan sokaklarda gecikme bugün yaklaşık 334 s, S1 ile 567 s, B1 ile 243 s. Basmane de
yavaşlıyor: araç başına 57 s yerine 131 s. Bunu kabul etmeyen bir şehir için önerimiz B1 ve sokak düzenlemeleri.

**"Ambulans hedefi %50 idi?"**
Tutmadı, ama yaklaştık: bugünkü planlarla −%45. Boş sokaklarda ve bütün ışıklar yeşilken bile kazanç en çok
%52 olurdu; yani mümkün olanın %87'sini alıyoruz.

**"Sonuçları seçerek mi gösteriyorsunuz?"**
Hayır. Değerlendirme planı testten önce depoya kaydedildi: 12 ayrı test tohumu, bir kez. Ayarlar
başka tohumlarda yapıldı. Anlamsız ve olumsuz sonuçlar da raporda.

**"Kamera ışıkları yönetiyor mu?"**
Hayır, hiçbir zaman. Kamera sayımı yalnızca simülasyona kaç araç gireceğini ayarlar. Elle sayımla
karşılaştırdık: canlı sayım araçların %46'sını yakalıyor, çevrimdışı sayım %71'ini; bu yüzden
kamera sayılarını gerçek hacim diye sunmuyoruz.

**"Belediyenin sunucusunu yormuyor musunuz?"**
Tek bağlantı, hafta içi 09:00–17:00, oturum en çok 45 dakika, toplam en çok 120 dakika. 403/429 ya
da beklenmeyen kopmada duruyoruz. Görüntü ya da adres depoya girmiyor; yalnızca sayılar.

**"Güvenlik nasıl garanti?"**
Her değişiklik faz makinesinden geçer: yeşil 10–60 s, sarı 3 s, tüm-kırmızı 1 s, çakışan yeşil asla.
1.872 değerlendirme koşusunda 0 ihlal var. Gerçek donanımda kilitleme ve watchdog yetkili; o kısım Tolga'da.

**"Maliyet nerede?"**
CAPEX/OPEX ve sahadan kuyruk analizi Ayça'da, donanımın < 35 ms ölçümü Tolga'da sürüyor. Sonuç
kartında "pending" görünüyorlar.

## Kontrol listesi

**Gece önce:**

- [ ] `make demo` baştan sona çalıştı, `make demo-check` her satırda ok
- [ ] Her sekmeyi bir kez tıkla; Shadow baseline'ı bir kez dene
- [ ] `make presentation` çalıştı; `presentation/video/*.mp4` var (yedek)
- [ ] Dizüstü şarjda; uyku kapalı (`caffeinate -d`)
- [ ] Projektör 1280×720, açık ve koyu tema ile denendi

**30 dakika önce:**

- [ ] Docker Desktop açık; `make demo`, sonra `make demo-check`
- [ ] Giriş yapıldı (admin); dil ve tema seçildi; bildirimler kapalı
- [ ] Yedek videolar ve figürler ayrı pencerede açık
- [ ] Sunumdan sonra: `make demo-stop`
