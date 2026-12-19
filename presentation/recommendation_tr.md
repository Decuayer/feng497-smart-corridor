# Alsancak–Konak'ta trafiği rahatlatmak: belediyeye öneri

Durum: **taslak; sayılar kayıtlı son değerlendirmeyi bekliyor.** İzmir Akıllı Koridor projesinin (FENG 497)
benzetim çalışmasıdır. Buradaki hiçbir sonuç saha ölçümü değildir ve proje hiçbir gerçek trafik ışığını
yönetmez. İngilizce sürüm: [`docs/congestion/RECOMMENDATION.md`](../docs/congestion/RECOMMENDATION.md).

## 1. Yönetici özeti

BEKLİYOR: son değerlendirmeden sonra yazılacak.

## 2. Teşhis

**Zirve saatlerde ne oluyor?** Dijital ikiz, sabah sayımlarının %100'ünü, akşam ise bunun 1,14 katını yola
çıkarıyor. Sokaklar bunun tamamını taşıyamıyor. Ağda yaklaşık 2.150 araçtan sonra eklenen her araç, geçebilen
araç sayısını düşürüyor. Bugünküne benzer planlarla akşam zirvesi yaklaşık bir saat bu sınırın üzerinde kalıyor.

**En kötü yerler.** Altı pilot kavşak içinde en uzun gecikme Basmane ve Çankaya'da, ardından Alsancak Garı'nda.
Lozan ve Montrö hâlâ akıyor.

| Neden | Benzetim ne gösteriyor? | Sinyaller çözebilir mi? |
|---|---|---|
| Sokakların taşıyabileceğinden fazla araç | İki zirvede de araçlar bölgeye giremeden bekliyor | **Hayır.** Sinyal yalnızca kimin nerede bekleyeceğini belirler |
| Tıkanan kavşaklar (geri taşma) | Öndeki sokak dolu olduğu için yeşil süre boşa gidiyor | Kısmen: daha iyi süreler bunu yaklaşık yarıya indiriyor |
| Sinyal süreleri | Yalnızca sabit planları yeniden ayarlamak bile gecikmeyi azaltıyor | Evet |
| Çakışan dönüşler | Çankaya'da Gazi Osman Paşa Bulvarı'ndan sola dönüşler kaldırılınca iki zirvede de gecikme düşüyor; diğer üç yasağın hiçbiri iki zirvede birden fayda sağlamadı | Kısmen |
| Şeritte duran otobüsler | Otobüs cepleri iki zirvede de gecikmeyi azaltıyor | Hayır, bu kaldırım alanı konusu |
| Ana arterde park | Belirsiz: park etüdü yok; varsayılan parkı kaldırmak fayda sağlamadı | Hayır |

**Sinyaller kapasite yaratmaz.** Talep kapasiteyi aştığında sinyal kontrolü kuyrukları dağıtır ve zararı
sınırlar. Geri kalanı için kaldırım alanı, daha az çakışma ya da daha az araç gerekir.

## 3. Seçenekler

Bugünküne benzer planlara göre toplam gecikmedeki değişim ve %95 güven aralığı. "Belirgin", karşılaştırma
sayısına göre düzeltildikten sonra istatistiksel olarak anlamlı demektir. Maliyet sınıfı, zorluk ve risk bizim
mühendislik değerlendirmemizdir (VARSAYIM), maliyet tahmini değildir.

<!-- auto:appraisal -->
<!-- /auto -->

Tüm sayılar: [sonuçlar v2.0](../ai/reports/results_v2.0/REPORT.md).

## 4. Önerilen paket

Her adım tek başına da yararlıdır ve bugünkü sokaklardaki bugünkü planlarla karşılaştırılmıştır.

<!-- auto:steps -->
<!-- /auto -->

Sokak düzenlemeleri için saha kararı gerekir. Benzetim, modellenen hatlardaki bütün ESHOT duraklarında cep
olduğunu varsayar; bu üst sınırdır.

## 5. Benzetimden sokağa

| Aşama | Süre | Ne yapılır? | Devam koşulu |
|---|---|---|---|
| 0: veri | 1–2 ay | Belediye aşağıdaki verileri sağlar, ikiz yeniden ayarlanır | Sayım noktalarında aralıkların %85'inde GEH < 5 |
| 1: gölge çalışma | en az 4 hafta | Kontrolcü hesaplar ama hiçbir şeyi yönetmez; kararları gerçek planlarla karşılaştırılır | Kayıtta güvenlik ihlali yok, algılayıcılar zamanın en az %95'inde çalışıyor |
| 2: gözetimli pilot | her kol için en az 2 hafta | Bir ya da iki kavşak, donanım kilidi etkin, zirvelerde operatör başında | Aşağıdaki başarı ölçütleri |
| 3: yaygınlaştırma | adım adım | Her seferinde bir kavşak, sonra koridor | Her adımda 2. aşamanın denetimi tekrarlanır |

**0. aşama için gereken veriler** (İzBB ve İZUM): sinyal planları, ofsetler ve kontrolcü tipleri; altı kavşakta
akşamı da kapsayan dönüş sayımları; algılayıcı verileri ve sayım noktalarının kesin yeri; durak yerleri ve
bekleme süreleri; park etüdü; olay kayıtları.

**2. aşama nasıl ölçülür?** Günler bugünkü plan (A) ile yeni kontrol (B) arasında dönüşümlüdür; haftanın günleri
eşleştirilir, her birinden en az iki hafta vardır. Tatiller, olaylar ve yağmur kaydedilir, sonradan silinmez.
Ölçütler ilk günden önce yazılır.

| Ne? | Nasıl ölçülür? | Başarı | Geri dönüş |
|---|---|---|---|
| Yaklaşımlardaki gecikme | Kamera ya da algılayıcı, araç başına gecikme | %95 aralığı, benzetimdeki kazancın en az yarısını gösterir | Üst üste 3 B gününde A'dan kötü |
| Koridor yolculuk süresi | İzBB yolculuk süreleri | Kısalır, aralık sıfırı içermez | Olaysız bir B gününde %10'dan fazla uzar |
| Yan sokaklar | Devre başına en uzun bekleme | A'dan en çok %20 uzun | Bekleyen bir araç 180 saniyeden uzun tutulur |
| Otobüsler | ESHOT araç konumları | Yavaşlamaz | Bir hafta boyunca %10'dan fazla yavaşlar |
| Güvenlik | Kontrolcü kaydı ve donanım kilidi | 0 ihlal | **Herhangi bir** ihlal: hemen yerel plan |

Donanım kilidi ve bekçi devresi (watchdog) her aşamada yazılımın üstündedir. Bağlantı koparsa kavşak yerel
planına döner. Kilidin kendisi donanım iş paketindedir (bekliyor: Tolga).

## 6. Değeri ne olabilir?

Yalnızca bir iş gününün benzetilen iki 90 dakikalık zirvesi sayılır; günün geri kalanına yayılmaz. Aralıklar,
benzetimin güven aralığını bütün girdi aralıklarıyla birleştirir.

<!-- auto:impact -->
<!-- /auto -->

| Girdi | Aralık | Kaynak |
|---|---|---|
| İş günü | 240–250 | VARSAYIM |
| Araç başına kişi | 1,2–1,5 | VARSAYIM; otobüs yolcuları sayılmaz |
| Bir saatin değeri | Aylık 45.777 TL işgücü maliyetinin %30–100'ü | TÜİK işgücü maliyeti 2024; paylar Dünya Bankası TRN-15 notuna (2005) göre |
| Yakıt | Litre başına 76,20–87,33 TL | İzmir pompa fiyatları, 19.12.2026 |

Ücretler 2024, yakıt fiyatları Aralık 2026 tarihlidir. Maliyetler bu tahminde yoktur: CAPEX ve OPEX analizi
ayrı bir iş paketidir (bekliyor: Ayça).

## 7. Sınırlar

- **İkiz kusursuz bir kopya değildir.** İki sabah sayımının %87–89'unu taşır ve iki zirvede de alışılmış doğruluk
  hedefini (GEH) tutturamaz. Bölge içinde akşam sayımı yoktur. Gözlenen üç hızdan biri çok uzaktır
  ([doğrulama raporu](../simulation/validation/REPORT_v2.md)).
- **"Bugünkü planlar" varsayımdır.** Gerçek planları bilmiyoruz. Onlar bizimkinden iyiyse kazanç daha küçük olur.
  Yeniden ayarlanmış planlarla (B1) karşılaştırma buna bağlı değildir.
- **Sürücüler uyum sağlamaz.** Hızlanan sokaklar yeni araç çekebilir; yasaklanan dönüşler trafiği bölge dışına
  kaydırabilir.
- **Modellenmeyenler:** yayalar, tramvay, bisikletler, şerit arasından geçen motosikletler, hava durumu.
- **Ana sonuçlarda sayımlar kusursuz varsayılır.** Arızalar ayrıca sınanır. Kendi kamera sayımımız bir öğle kaydında
  araçların %71'ini buluyor; bu, sinyal yönetmek için yeterli değildir.
- Bu projede kamera verisi hiçbir zaman sinyalleri yönetmez; yalnızca benzetimdeki talebi ayarlar.
