# Canlı demo senaryosu (12–15 dakika)

Demir için. Bütün sayılar simülasyondan (SUMO dijital ikizi `izmir_twin_v2`); gerçek bir trafik
ışığına hiçbir komut gitmez. Sayıların kaynağı: `ai/reports/results_v3.0/REPORT.md`; sokak
düzenlemeleri ve karne için `ai/reports/results_v2.0/REPORT.md`.

**Başlatma (sunumdan 30 dk önce):**

```bash
make demo          # tarayıcı: http://localhost:3000, giriş: .env içindeki AUTH_USERS (admin)
make demo-check    # ısınmayı bekler (en çok 3 dk); her satır "ok" olmalı
```

**Telefon:** uygulama simülatörde ya da telefonda açık ve giriş yapılmış olmalı (`mobile/README.md`).

**Dil:** sağ üstten **Türkçe** seçin. Aşağıdaki sekme ve düğme adları Türkçe arayüzdeki adlardır.

**Canlı kamera yok:** Belediye sunucusunun kuralları gereği kamera yalnızca hafta içi 09:00–17:00
arasında açılır. "Kamera → ikiz" sekmesi kayıtlı oturumu gösterir ve bunu yazar.

## Akış, dakika dakika

"B planı" videolarının hepsi `presentation/video/` klasöründedir.

| Süre | Ne yapılır (tıkla) | Ne söylenir | Seyirci ne görür | B planı |
|---|---|---|---|---|
| 0:00–1:30 | **Genel bakış** | "Soru şu: Alsancak neden kilitleniyor ve ne yapılabilir? Her şey simülasyonda." | Sorun, teşhis, denenen seçenekler, öneri | Slayt 2 |
| 1:30–3:00 | **Önce / sonra** (kendiliğinden oynar; durursa **Oynat**) | "Aynı trafik, aynı tohum. Solda bugünkü planlar (varsayım), sağda uyarlamalı kontrol. Kırmızı noktalar duran araçlar." | İki harita yan yana, toplam gecikme sayacı | `2_once_sonra.mp4` |
| 3:00–5:00 | **Canlı kontrol**, **Gölge simülasyon**'u işaretle (kutu birkaç saniye sonra dolar), hız ×4 | "Şimdi iki simülasyon aynı anda çalışıyor: bizim strateji ve bugünkü planlar, aynı trafikle. İkisi de önce ısınıyor." | Karşılaştırma tablosu dolmaya başlar | Gölge açılmazsa **Önce / sonra** ile devam |
| 5:00–6:30 | Stratejiyi **B1** yap, sonra yeniden **S1** | "Her ışık kendi fazının sonunda değişir; sarı ve tüm-kırmızı hiç kesilmez. Tablo her değişimde sıfırdan başlar." | Durum satırında yeni strateji, günlükte değişiklik | **Sonuçlar** sekmesindeki seçenekler tablosu |
| 6:30–7:30 | Kaza için sokak ve şerit seç, **Şeridi kapat** | "Bir şerit kapandı; iki simülasyonda da aynı anda." | Haritada kaza, uyarı; telefonda bildirim | `1_alsancak_aksam_sikisikligi.mp4` |
| 7:30–9:30 | **Telefonda**: Kontrol, ambulans gönder, onayla | "Operatör sahada da olsa ambulansı telefondan gönderebilir. İstek imzalıdır, izinler sunucuda denetlenir. Işıklar sırayla yeşile döner." | Aynı ambulans panelde ve telefonda, geri sayımla | Paneldeki **Ambulans gönder**; o da olmazsa `3_ambulans_yesil_dalga.mp4` |
| 9:30–10:30 | **Tıkanıklık** | "Ağda kritik eşik 2.150 araç: üstünde sokaklar birbirini tıkar. Kuyruğun nedeni de yazar: ışık mı, arkadaki dolu sokak mı?" | Darboğaz tablosu, hizmet düzeyi | Slayt 6 |
| 10:30–11:15 | **Yeşil dalga** | "Tek bir kayıtlı koşu: yeşil dalga ile 283 s, onsuz 584 s. Genel sonuç 12 tohumdan geliyor." | Zaman–mesafe diyagramı | `greenwave_timespace.mp4` |
| 11:15–12:00 | **Kamera → ikiz** | "Bu gerçek bir kayıt, 24 Aralık sabahı. Kamera yalnızca sayar; ışıkları yönetmez." | Kayıtlı sayımlar, saat ve tarihle | Slayt 12 |
| 12:00–13:30 | **Sonuçlar** | "Üstteki kart son sonuçlar. En az gecikme öğrenen ışık seçiminde. Güvenlik ihlali 0, bu hedef tuttu; tutmayanları da gösteriyoruz." | Sonuç kartı, %95 güven aralıkları | Slayt 7 |
| 13:30–14:15 | Üstteki listeden bir pilot alan seç | "Aynı yöntem iki yeni alanda. Birinde işe yarıyor, birinde yaramıyor. Trafik orada varsayım; bu bir kazanç tahmini değil." | Kayıtlı simülasyon, uyarı şeridiyle | Slayt 10 |
| 14:15–15:00 | Slayta dön | "Işıklar kapasite yaratmaz; var olanı daha iyi dağıtır. Sıradaki adım sahada ölçüm." | Sınırlar, saha planı | – |

## Beklenen sayılar (ezber için)

Son sonuçlar (v3.0), 12 test tohumu. Değişimler bugünkü planlara (varsayım) göredir. "Aşırı yük", normal akşamın
yaklaşık üçte bir üzeridir; canlı gösterim ve videolar bu trafikte çalışır.

| Toplam gecikme | Sabah zirvesi | Akşam zirvesi | Akşam aşırı yükü |
|---|---|---|---|
| S3-seçim, öğrenen ışık seçimi | **−%18** | **−%8** | −%22 |
| S1, max-pressure | −%13 | −%6 | −%28 |
| B1, yeniden ayarlanan sabit planlar | −%10 | −%4, belirgin değil | −%19 |
| Ambulans, yeşil dalga (bugünkü planlarla) | −%45 | −%44 | −%46 |

Sokak düzenlemeleri yalnızca v2.0'da denendi:

| Toplam gecikme | Akşam aşırı yükü | Sabah |
|---|---|---|
| B1 + sokak düzenlemeleri | −%27 | −%25 |
| S1 + sokak düzenlemeleri | −%32 | −%31 |

Güvenlik ihlali: 2.844 koşuda 0 (v2.0 ve v3.0).

## Bir şey bozulursa

| Belirti | Yapılacak |
|---|---|
| Panel açılmıyor / bağlantı yok yazıyor | `make demo-check`. Olmazsa **Önce / sonra**, **Yeşil dalga** ve **Sonuçlar** dosyadan çalışır; onlarla devam et |
| Canlı sayılar boş | Isınma sürüyor (senaryo, sıfırlama ya da gölge açıldıktan sonra); 1–3 dk bekle |
| Gölge simülasyon kapandı | Canlı simülasyon devam eder; kutuyu yeniden işaretle (simülasyon baştan başlar) |
| Strateji yerine Webster çalışıyor | Öğrenilmiş modelin dosyası yok (`make checkpoints`). "Güvenli geri dönüş" diye anlat |
| Ambulans görünmüyor | Panelden **Ambulans gönder**; olmazsa **Yeşil dalga** sekmesi |
| Telefon bağlanmıyor | Paneldeki düğmelerle devam et; aynı izinler ve aynı komutlar |
| İnternet yok | `make demo` yine açılır (son kurulan imajlarla); yalnızca haritanın zemini gri kalır |
| Bilgisayar yavaş | Gölge simülasyonu kapat, hız ×1 |
| Hiçbir şey çalışmıyor | `presentation/video/*.mp4` ve `presentation/figures/` |

## Olası sorular

Kısa ve dürüst cevaplar: [`qa_tr.md`](qa_tr.md).

## Kontrol listesi

**Gece önce:**

- [ ] `make demo` baştan sona çalıştı, `make demo-check` her satırda ok
- [ ] Her sekmeyi bir kez tıkla; gölge simülasyonu ve telefondan ambulansı bir kez dene
- [ ] `make presentation` çalıştı; `presentation/video/*.mp4` var (yedek)
- [ ] Dizüstü şarjda; uyku kapalı (`caffeinate -d`)
- [ ] Projektör 1280×720, açık ve koyu tema ile denendi

**30 dakika önce:**

- [ ] Docker Desktop açık; `make demo`, sonra `make demo-check`
- [ ] Giriş yapıldı (admin); dil ve tema seçildi; bildirimler kapalı
- [ ] Yedek videolar ve figürler ayrı pencerede açık
- [ ] Sunumdan sonra: `make demo-stop`
