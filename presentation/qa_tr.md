# Soru-cevap kâğıdı

Bütün sayılar simülasyondan, aksi yazmıyorsa. Kaynak: `ai/reports/results_v2.0/REPORT.md`.

## Bu gerçek mi?

Hayır. Sonuçların hepsi bilgisayar simülasyonundan. Gerçek olan üç şey var: sokak haritası, belediyenin araç
sayımları ve Tekel kamerasının kayıtları.

## Peki ağ gerçeğe ne kadar yakın?

Sokaklar OpenStreetMap'ten, 38 ışık. Talep kısılmadı: sabah sayımlarının %100'ü; akşam için ayrı
sayım yok, sabah sayımları günlük profille ölçeklendi. Doğrulama her hedefi tutmuyor: GEH < 5 olan
zaman dilimi oranı sabah %38, akşam %0 (hedef %85). Ağın ortalama hızı beklenen aralıkta, ama
gözlenen üç noktasal hızdan biri çok sapıyor. Bu yüzden stratejileri aynı ikizde karşılaştırıyoruz;
"İzmir'de şu kadar dakika kazanılır" demiyoruz. Bugünkü sinyal planları da varsayım; gerçek
planları belediyeden istiyoruz.

## Neden yapay zekâ değil de kural tabanlı bir yöntem öneriyorsunuz?

Çünkü burada daha iyi çıktı. Öğrenen yöntemler iki zirvede de yeniden ayarlanmış sabit planlardan kötüydü: en
iyisi akşam %16, sabah %31 daha fazla gecikme verdi. Max-pressure'ı açıklamak ve denetlemek de daha kolay.
Bu, öğrenen yöntemler hiçbir yerde işe yaramaz demek değil; bu ağda ve bu eğitimle kazanmadılar.

## Yan sokaklar ne oluyor?

S1 ile uzuyor. En kötü yan sokaklarda gecikme bugün yaklaşık 334 s, S1 ile 567 s, B1 ile 243 s. Basmane de
yavaşlıyor: araç başına 57 s yerine 131 s. Bunu kabul etmeyen bir şehir için önerimiz B1 ve sokak düzenlemeleri.

## Ambulans hedefi %50 idi?

Tutmadı, ama yaklaştık: bugünkü planlarla −%45. Boş sokaklarda ve bütün ışıklar yeşilken bile kazanç en çok
%52 olurdu; yani mümkün olanın %87'sini alıyoruz.

## Sonuçları seçerek mi gösteriyorsunuz?

Hayır. Değerlendirme planı testten önce depoya kaydedildi: 12 ayrı test tohumu, bir kez. Ayarlar
başka tohumlarda yapıldı. Anlamsız ve olumsuz sonuçlar da raporda.

## Kamera ışıkları yönetiyor mu?

Hayır, hiçbir zaman. Kamera sayımı yalnızca simülasyona kaç araç gireceğini ayarlar. Elle sayımla
karşılaştırdık: canlı sayım araçların %46'sını yakalıyor, çevrimdışı sayım %71'ini; bu yüzden
kamera sayılarını gerçek hacim diye sunmuyoruz.

## Hangi kameralar canlı?

Sunum sırasında hiçbiri. Sayım yapılan tek kamera Tekel Meydanı; panelde onun gerçek kaydı saat ve tarihiyle
oynatılıyor. "SYNTHETIC" yazan kameralar deneme verisidir. Kapalı ya da sayıma uygun olmayan kameralar listede öyle
işaretli.

## Belediyenin sunucusunu yormuyor musunuz?

Tek bağlantı, hafta içi 09:00–17:00, oturum en çok 45 dakika, bu teslim için toplam en çok 180 dakika. 403/429 ya
da beklenmeyen kopmada duruyoruz. Görüntü ya da adres depoya girmiyor; yalnızca sayılar.

## Güvenlik nasıl garanti?

Her değişiklik faz makinesinden geçer: yeşil 10–60 s, sarı 3 s, tüm-kırmızı 1 s, çakışan yeşil asla.
1.872 değerlendirme koşusunda 0 ihlal var. Gerçek donanımda kilitleme ve watchdog yetkili; o kısım Tolga'da.

## Maliyet nerede?

CAPEX/OPEX ve sahadan kuyruk analizi Ayça'da, donanımın < 35 ms ölçümü Tolga'da sürüyor. Sonuç
kartında "pending" görünüyorlar.
