# Soru-cevap kâğıdı

Bütün sayılar simülasyondan, aksi yazmıyorsa. Kaynak: `ai/reports/results_v3.0/REPORT.md` ve
`ai/reports/results_v2.0/REPORT.md`.

## Bu gerçek mi?

Hayır. Sonuçların hepsi bilgisayar simülasyonundan. Gerçek olan üç şey var: sokak haritası, belediyenin araç
sayımları ve sekiz kameranın kayıtları.

## Peki ağ gerçeğe ne kadar yakın?

Sokaklar OpenStreetMap'ten, 38 ışık. Talep kısılmadı: sabah sayımlarının %100'ü; akşam için ayrı
sayım yok, sabah sayımları günlük toplamların oranıyla (0,85) ölçeklendi. Doğrulama her hedefi tutmuyor: GEH < 5 olan
zaman dilimi oranı sabah %38 (hedef %85); eski, fazla yüklü akşamda %0. Ağın ortalama hızı beklenen aralıkta, ama
gözlenen üç noktasal hızdan biri çok sapıyor. Bu yüzden stratejileri aynı ikizde karşılaştırıyoruz;
"İzmir'de şu kadar dakika kazanılır" demiyoruz. Bugünkü sinyal planları da varsayım; gerçek
planları belediyeden istiyoruz.

## Yapay zekâ ne kattı?

İki şey denedik. Işığı doğrudan yöneten derin öğrenme kaybetti: yeniden ayarlanmış sabit planlardan kötüydü, bunu saklamıyoruz.
Hangi ışığın uyarlanacağını, hangisinin sabit planda kalacağını öğrenen seçim (S3-seçim) ise iki zirvede de en az
gecikmeyi verdi: sabah %18, akşam %8 daha az. Işığı o anda yine açıklanabilir bir kural ya da sabit plan yönetiyor.

## Neden doğrudan onu önermiyorsunuz?

İki eksiği var. Üç eğitim farklı ışıklar seçti, 38 ışığın yalnızca 8'i ortak. Algılayıcı arızasıyla da denenmedi. Önce
gölge modunda ve arıza testinde görmek istiyoruz. İlk adım, yeni donanım istemeyen B1; o da yalnız zirvede, çünkü
zirve dışında bugünkünden %9 daha kötü.

## Yan sokaklar ne oluyor?

Max-pressure ile uzuyor: en yavaş araçlarda sabah 309 s yerine 484 s, akşam 176 s yerine 361 s. S3-seçim ile artış yok:
204 s ve 154 s. Bunu çözsün diye yaptığımız adil sürüm bekletmedi ama kazancı da kaybetti.

## Alsancak'taki sıkışıklığı çözdünüz mü?

Hayır, azalttık, o da simülasyonda. Işıklar yeni yol eklemez. Trafiği bugünkü planlara göre ayarlamadan kurduğumuzda sabah kazancı
küçülüyor: max-pressure %5, S3-seçim için fark belirgin değil.

## Başka semtlerde de işe yarar mı?

Kendiliğinden değil. Yeşilyurt–Köstence'de max-pressure sabah gecikmeyi %51 azalttı, Konak güneybatısında %80 artırdı.
İki alanda da trafik varsayım; bu bir taşıma denemesi, kazanç tahmini değil.

## Ambulans hedefi %50 idi?

Tutmadı, ama yaklaştık: bugünkü planlarla sabah −%45, akşam −%44. Boş yolda bile kazanç en çok %51 olurdu. Dalgayı daha
erken başlatmak akşam yalnızca 8 s kazandırdı ama diğer trafiğin gecikmesini %40 artırdı; onu kullanmıyoruz.

## Sonuçları seçerek mi gösteriyorsunuz?

Hayır. Değerlendirme planı testten önce depoya kaydedildi: 12 ayrı test tohumu, bir kez. Ayarlar
başka tohumlarda yapıldı. Anlamsız ve olumsuz sonuçlar da raporda.

## Kamera ışıkları yönetiyor mu?

Hayır, hiçbir zaman. Kamera sayımı yalnızca simülasyona kaç araç gireceğini ayarlar. Tekel'de elle sayımla karşılaştırdık:
çevrimdışı sayım araçların öğlen %71'ini, sabah zirvesinde %92'sini yakalıyor; zirvede çizgide bekleyen araçlar iki kez sayılabildiği için
toplam %15 fazla. Canlı model %46'da kalıyor. Bu yüzden kamera sayılarını gerçek hacim diye sunmuyoruz. Elle sayımı yapay zekâ
asistanı yaptı; bir kişinin tekrarlaması gerekiyor. 24 Aralık öğleden sonraki kayıt sunucu
tarafından birkaç dakikada kesildi; akşam talebini kamerayla doğrulayamadık, tahmindir.

## Hangi kameralar canlı?

Sunum sırasında hiçbiri. Panelde dokuz kameranın gerçek kaydından sayılar, saat ve tarihiyle oynatılıyor. Sekizinin
sayımını kullanıyoruz; Tepecik'inki güvenilir değil. "SYNTHETIC" yazan kameralar deneme verisidir. Kapalı ya da sayıma uygun olmayan kameralar listede öyle
işaretli.

## Belediyenin sunucusunu yormuyor musunuz?

Tek bağlantı, hafta içi 09:00–17:00, oturum en çok 45 dakika, bu teslim için toplam en çok 180 dakika. 403/429 ya
da beklenmeyen kopmada duruyoruz. Görüntü ya da adres depoya girmiyor; yalnızca sayılar.

## Güvenlik nasıl garanti?

Her değişiklik faz makinesinden geçer: yeşil 10–60 s, sarı 3 s, tüm-kırmızı 1 s, çakışan yeşil asla.
2.844 değerlendirme koşusunda 0 ihlal var. Gerçek donanımda kilitleme ve watchdog yetkili; o kısım Tolga'da.

## Maliyet nerede?

CAPEX/OPEX ve sahadan kuyruk analizi Ayça'da, donanımın < 35 ms ölçümü Tolga'da sürüyor. Sonuç
kartında "bekliyor" görünüyorlar.
