# Alsancak–Konak'ta trafiği rahatlatmak: belediyeye öneri

Durum: son hali, 24.12.2026, sonuçlar v3.0 ile güncellendi. İzmir Akıllı Koridor projesinin (FENG 497)
benzetim çalışmasıdır. Buradaki hiçbir sonuç saha ölçümü değildir ve proje hiçbir gerçek trafik ışığını
yönetmez. İngilizce sürüm: [`docs/congestion/RECOMMENDATION.md`](../docs/congestion/RECOMMENDATION.md).

## 1. Yönetici özeti

Zirve saatlerde Alsancak–Konak'a, sokakların taşıyabileceğinden fazla araç girmek istiyor. Bu durumu bir
dijital ikizde kurduk ve seçenekleri aynı trafikte karşılaştırdık: önceden kaydedilmiş bir planla 12 test
tohumunda 1.872 koşu. Hiçbir koşuda sinyal güvenlik sınırı aşılmadı.

**Önerimiz, bu sırayla üç adım:**

1. **Sabit planları şimdi yeniden ayarlayın (B1).** Yeni donanım gerekmez. Toplam gecikme akşam zirvesinde %18,
   sabah zirvesinde %9 azalır. Yalnızca zirvelerde kullanın: zirve dışında aynı yöntemle hazırlanan planlar
   bugünkünden %11 daha kötüydü.
2. **İki sokak düzenlemesine karar verin:** otobüs cepleri ve Çankaya'da Gazi Osman Paşa Bulvarı'ndan sola dönüş
   yasağı. B1 ile birlikte gecikmeyi akşam %27, sabah %25 azaltırlar.
3. **Uyarlamalı kontrolü (S1, max-pressure) gözetimli bir pilotta deneyin.** En düşük gecikme bunda: akşam %24,
   sabah %10 daha az; sokak düzenlemeleriyle birlikte %32 ve %31.

**S1'in bedeli.** Akşam B1'den %7 daha iyi, sabah ise aralarında belirgin bir fark yok. En kötü yan
sokaklarda bekleme B1'dekinin iki katını aşıyor. Basmane ve Yeşildere'den Cumhuriyet Bulvarı'na giden yol
epey yavaşlıyor. Çalışan algılayıcılar da şart: %10'u bozulunca kazanç belirgin olmaktan çıkıyor, tek tek koşularda
bugünkünden kötü sonuç bile görülüyor. **Bunu kabul etmeyen bir şehir B1 ve sokak düzenlemeleriyle yetinmelidir.**

**Ambulanslar.** Yeşil dalga, bugünkü planlarla yolculuğu %45 kısaltıyor. Bu, bu sokaklarda mümkün olanın
%87'si ve %50'lik hedefin biraz altında.

**Güncelleme, 24.12.2026 (sonuçlar v3.0).** Yukarıdaki akşam talebi, sabah sayımlarının 1,14 katı alınarak kurulmuştu.
Aynı belediye verisinin günlük toplamları 0,85 veriyor. Buradaki bütün "akşam" sonuçları ve onlara dayanan yıllık
tasarruflar, normal bir akşamın yaklaşık üçte bir üzerindeki bir aşırı yükü anlatıyor. Doğru katsayıyla yeni bir
değerlendirme yaptık (önceden kaydedilmiş plan, 972 koşu, yeni tohumlar):

| Bugünkü planlara göre toplam gecikme | Sabah zirvesi | Akşam zirvesi |
|---|---|---|
| B1, yeniden ayarlanan sabit planlar | −%9,6 ± 4,0 | −%4,4 ± 3,5, belirgin değil |
| S1, max-pressure | −%12,7 ± 5,0 | −%6,2 ± 2,6 |
| S3-seçim, öğrenen ışık seçimi | −%17,6 ± 4,0 | −%8,0 ± 2,9 |

Önerimizde değişen:

- **1. adım duruyor**, öncelikle sabah zirvesi için. Normal bir akşamda B1'in kazancı belirgin değil.
- **3. adımda artık iki aday var.** S3-seçim, hangi ışığın kuyruğu izleyeceğini, hangisinin sabit planda kalacağını
  öğreniyor. En az gecikme onda, yan sokaklar da daha uzun beklemiyor. Ama algılayıcı arızasıyla denenmedi ve üç eğitimin
  ortak seçtiği ışık 38'de yalnızca 8. Bu yüzden önce ikisi de gölge modunda ve arıza testinde, sonra iyi olan pilotta.
- Sokak düzenlemeleri yeniden denenmedi. Akşam sayıları yalnızca aşırı yük için geçerli.

**Bütün yüzdeler, bugünkü sinyal planlarının varsayıldığı bir benzetimden geliyor.** Bu yüzden sıradaki adım
doğrudan geçiş değil, veri ve gölge çalışmadır (5. bölüm).

## 2. Teşhis

**Zirve saatlerde ne oluyor?** Dijital ikiz, sabah sayımlarının %100'ünü, akşam ise bunun 1,14 katını yola
çıkarıyor. Sokaklar bunun tamamını taşıyamıyor. Ağda yaklaşık 2.150 araçtan sonra eklenen her araç, geçebilen
araç sayısını düşürüyor. Bugünküne benzer planlarla değerlendirdiğimiz 90 dakikanın 66'sı bu sınırın üzerinde geçiyor.

**En kötü yerler.** Altı pilot kavşak içinde en uzun gecikme Basmane ve Çankaya'da, ardından Alsancak Garı'nda.
Lozan ve Montrö hâlâ akıyor. Sabah 13, akşam 15 ışıkta, öndeki dolu sokak yeşili toplamda en az bir dakika
boşa çıkarıyor.

| Neden | Benzetim ne gösteriyor? | Sinyaller çözebilir mi? |
|---|---|---|
| Sokakların taşıyabileceğinden fazla araç | İki zirvede de araçlar bölgeye giremeden bekliyor | **Hayır.** Sinyal yalnızca kimin nerede bekleyeceğini belirler |
| Tıkanan kavşaklar (geri taşma) | Öndeki sokak dolu olduğu için yeşil süre boşa gidiyor | Kısmen: akşam, yeniden ayarlanan planlar bunu %45, S1 %34 azaltıyor |
| Sinyal süreleri | Yalnızca sabit planları yeniden ayarlamak bile gecikmeyi azaltıyor | Evet |
| Çakışan dönüşler | Çankaya'da Gazi Osman Paşa Bulvarı'ndan sola dönüşler kaldırılınca iki zirvede de gecikme düşüyor; diğer üç yasağın hiçbiri iki zirvede birden fayda sağlamadı | Kısmen |
| Şeritte duran otobüsler | Otobüs cepleri iki zirvede de gecikmeyi azaltıyor | Hayır, bu kaldırım alanı konusu |
| Ana arterde park | Belirsiz: park etüdü yok. Altı sokağa eklenen park etmiş araçlar gecikmeyi %0–5 değiştirdi (üçer koşu) | Hayır |

**Sinyaller kapasite yaratmaz.** Talep kapasiteyi aştığında sinyal kontrolü kuyrukları dağıtır ve zararı
sınırlar. Geri kalanı için kaldırım alanı, daha az çakışma ya da daha az araç gerekir.

## 3. Seçenekler

Bugünküne benzer planlara göre toplam gecikmedeki değişim ve %95 güven aralığı. "Belirgin", karşılaştırma
sayısına göre düzeltildikten sonra istatistiksel olarak anlamlı demektir. Maliyet sınıfı, zorluk ve risk bizim
mühendislik değerlendirmemizdir (VARSAYIM), maliyet tahmini değildir.

<!-- auto:appraisal -->

| Seçenek | Akşam aşırı yükü, gecikme | Sabah zirvesi, gecikme | Yan sokaklar p95, akşam | Otobüsler, akşam | Maliyet sınıfı | Uygulama zorluğu | Ana risk |
| --- | --- | --- | --- | --- | --- | --- | --- |
| B1: sabit planları yeniden ayarlamak | −%18,4 (−20,4 … −16,5), belirgin | −%8,6 (−11,4 … −5,8), belirgin | −%27,2 (−63,2 … +8,8), belirgin değil | −%35,9 (−40,3 … −31,6), belirgin | hızlı kazanım | düşük: mevcut kontrolcülere yeni plan | trafik değişince planlar eskir |
| B2: araç uyarmalı | −%12,5 (−15,4 … −9,6), belirgin | +%23,9 (+19,3 … +28,5), belirgin kötü | +%54,2 (+9,9 … +98,5), belirgin değil | −%37,4 (−43,2 … −31,5), belirgin | orta | orta: her yaklaşımda algılayıcı | uzun yeşiller dolu sokakları besler |
| S1: max-pressure, sabit sıra | −%11,7 (−14,8 … −8,6), belirgin | +%9,8 (+5,4 … +14,2), belirgin kötü | +%40,0 (+10,6 … +69,4), belirgin değil | −%35,5 (−42,2 … −28,7), belirgin | orta | orta: her yaklaşımda kuyruk sayımı | güvenilir sayım ister |
| **S1: max-pressure** | −%23,9 (−27,4 … −20,4), belirgin | −%9,6 (−13,6 … −5,6), belirgin | +%69,9 (+35,0 … +104,9), belirgin değil | −%26,9 (−35,3 … −18,5), belirgin | orta | orta: her yaklaşımda kuyruk sayımı | yan sokaklar daha uzun bekleyebilir; yeşil sırası değişir |
| S2: DQN (v1.0 yöntemi) | +%7,9 (+3,1 … +12,7), belirgin değil | +%50,2 (+42,9 … +57,5), belirgin kötü | −%41,9 (−67,1 … −16,7), belirgin değil | −%13,4 (−25,0 … −1,8), belirgin değil | orta | yüksek: eğitim, izleme, yeniden eğitim | açıklaması zor; eğitim trafiğine bağlı |
| S3: tıkanıklığa duyarlı MARL | −%5,3 (−10,4 … −0,1), belirgin değil | +%19,7 (+12,0 … +27,5), belirgin kötü | +%1,4 (−16,2 … +19,0), belirgin değil | −%12,8 (−22,4 … −3,2), belirgin değil | orta | yüksek: eğitim, izleme, yeniden eğitim | açıklaması zor; eğitim trafiğine bağlı |
| S4: geri taşma koruması, S1 ile | −%18,3 (−22,8 … −13,7), belirgin | – | +%46,9 (+28,3 … +65,4), belirgin kötü | −%34,5 (−41,4 … −27,6), belirgin | hızlı kazanım | düşük: ek bir kural | hâlâ yararlı bir yeşili kısaltabilir |
| S5: sınırda giriş kontrolü, S1 ile | −%22,6 (−26,0 … −19,2), belirgin | – | +%93,0 (+51,1 … +134,8), belirgin kötü | −%29,7 (−36,1 … −23,2), belirgin | orta | orta: bölge genelinde araç sayımı | kuyruğu sınıra taşır |
| S6: sokak düzenlemesi (otobüs cepleri, Çankaya'da sola dönüş yasağı), S1 ile | −%32,4 (−36,6 … −28,2), belirgin | −%31,3 (−34,1 … −28,6), belirgin | +%68,2 (+26,6 … +109,9), belirgin değil | −%12,7 (−20,4 … −5,0), belirgin | orta | orta: kaldırım işi, levha, denetim | saha kararı gerekir; sola dönenler dolaşır |

<!-- /auto -->

Tüm sayılar: [sonuçlar v2.0](../ai/reports/results_v2.0/REPORT.md).

## 4. Önerilen paket

Her adım tek başına da yararlıdır ve bugünkü sokaklardaki bugünkü planlarla karşılaştırılmıştır.

<!-- auto:steps -->

| Adım | Akşam aşırı yükü, gecikme | Sabah zirvesi, gecikme | Yan sokaklar p95, akşam |
| --- | --- | --- | --- |
| B1: sabit planları yeniden ayarlamak | −%18,4 (−20,4 … −16,5), belirgin | −%8,6 (−11,4 … −5,8), belirgin | −%27,2 (−63,2 … +8,8), belirgin değil |
| S1: max-pressure | −%23,9 (−27,4 … −20,4), belirgin | −%9,6 (−13,6 … −5,6), belirgin | +%69,9 (+35,0 … +104,9), belirgin değil |
| B1: sabit planları yeniden ayarlamak + S6 | −%27,1 (−29,4 … −24,8), belirgin | −%25,4 (−28,7 … −22,1), belirgin | −%24,6 (−63,2 … +14,0), belirgin değil |
| S1: max-pressure + S6 | −%32,4 (−36,6 … −28,2), belirgin | −%31,3 (−34,1 … −28,6), belirgin | +%68,2 (+26,6 … +109,9), belirgin değil |

<!-- /auto -->

**S1 ile kötüleşenler** (akşam zirvesi, bugünkü planlara göre):

| | Bugün | B1 | S1 |
|---|---|---|---|
| Basmane'de araç başına gecikme | 57 s | 45 s | **131 s** |
| Yeşildere Cd. → Cumhuriyet Blv. | 9 dk | 10 dk | **15 dk** |
| Altınyol → Kordon | 4,5 dk | 4,4 dk | **6,7 dk** |
| En kötü yan sokaklarda gecikme (95. yüzdelik) | 334 s | 243 s | **567 s** |

Geri taşma koruması ve sınırda giriş kontrolü (S4, S5) S1'i iyileştirmedi. Öğrenen kontrolcüler (S2, S3) iki zirvede
de B1'den kötüydü. Hiçbiri pakette yok. Yalnızca altı pilot kavşağı değiştirmek akşam en çok %3 kazandırdı;
kazanç için bölgedeki bütün ışıklar gerekiyor.

Sokak düzenlemeleri için saha kararı gerekir. Benzetim, modellenen hatlardaki bütün ESHOT duraklarında cep
olduğunu varsayar; bu üst sınırdır.

## 5. Benzetimden sokağa

| Aşama | Süre | Ne yapılır? | Devam koşulu |
|---|---|---|---|
| 0: veri | 1–2 ay | Belediye aşağıdaki verileri sağlar, ikiz yeniden ayarlanır | Sayım noktalarında aralıkların %85'inde GEH < 5 |
| 1: gölge çalışma | en az 4 hafta | Kontrolcü hesaplar ama hiçbir şeyi yönetmez; kararları gerçek planlarla karşılaştırılır | Kayıtta güvenlik ihlali yok, algılayıcılar zamanın en az %95'inde çalışıyor |
| 2: gözetimli pilot | her kol için en az 2 hafta | Bir ya da iki kavşak, donanım kilidi etkin, zirvelerde operatör başında | Aşağıdaki başarı ölçütleri |
| 3: yaygınlaştırma | adım adım | Her seferinde bir kavşak, sonra koridor | Her adımda 2. aşamanın denetimi tekrarlanır |

**Küçük bir pilot neyi gösterebilir?** Bir iki kavşak, kontrolün güvenli olduğunu ve yerinde çalıştığını gösterir.
Bölgenin toplam kazancını gösteremez: yalnızca altı pilot kavşakta S1 akşam gecikmesini %2 değiştirdi, bu da belirgin
değil. Toplam kazanç ancak 3. aşamada ortaya çıkabilir.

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

| Büyüklük | B1: sabit planları yeniden ayarlamak | S1: max-pressure | S1: max-pressure + S6 |
| --- | --- | --- | --- |
| İş günü başına kazanılan araç-saat | 740 … 1.000 | 890 … 1.300 | 1.700 … 2.100 |
| Yılda kazanılan araç-saat | 180.000 … 250.000 | 210.000 … 330.000 | 410.000 … 530.000 |
| Yılda kazanılan yakıt (litre) | 260.000 … 460.000 | 390.000 … 660.000 | 660.000 … 980.000 |
| Yılda önlenen CO₂ (t) | 610 … 1.000 | 890 … 1.500 | 1.500 … 2.300 |
| Zamanın değeri (milyon TL/yıl) | 13 … 89 | 16 … 120 | 30 … 190 |
| Yakıtın değeri (milyon TL/yıl) | 20 … 40 | 29 … 57 | 50 … 85 |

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
