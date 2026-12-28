# Kanıt dizini

`evidence.yaml` dosyasından üretilir (`make evidence`); elle değiştirmeyin.

Hazır: 34 / 34. Hiçbir sonuç sahada, gerçek bir ışıkta ölçülmedi.

## Videolar

| No | Ne gösteriyor | Dosya | Kaynak | Kullanıldığı yer |
|---|---|---|---|---|
| V1 | Akşam aşırı yükünde Alsancak Garı'nda dur-kalk ve kuyruk | `presentation/video/1_alsancak_aksam_sikisikligi.mp4` (`make evidence` üretir) | Simülasyon, izmir_twin_v2, pm_peak_100 (aşırı yük), tohum 2000 | Slayt 2 |
| V2 | Aynı trafikte S1 ile daha az duran araç | `presentation/video/2_once_sonra.mp4` (`make evidence` üretir) | Simülasyon, izmir_twin_v2, pm_peak_100, tohum 2000, tek koşu | Slayt 8 |
| V3 | Yeşil dalga ambulansın önünü açıyor | `presentation/video/3_ambulans_yesil_dalga.mp4` (`make evidence` üretir) | Simülasyon, izmir_twin_v2, pm_peak_100, tohum 2000, tek koşu | Slayt 11 |
| V4 | Gerçek kamerada algılama, takip ve sayım | `_local/evidence/4_gercek_kamera_sayim.mp4` (yalnız bu bilgisayarda, `_local/evidence/`) | Tekel kaydı, 24.12.2026 09:20, 2 dakika | – |
| V5 | Aynı yaklaşımda gerçek ve simülasyon | `_local/evidence/5_gercek_ve_simulasyon.mp4` (yalnız bu bilgisayarda, `_local/evidence/`) | Tekel kaydı 24.12.2026 ve izmir_twin_v2, tek koşu | – |
| V6 | Pilot B'de işe yarıyor, Pilot A'da yaramıyor | `presentation/video/6_pilot_alanlar.mp4` (`make evidence` üretir) | Simülasyon, izmir_pilot_a ve izmir_pilot_b, am_peak_100, tohum 2000, tek koşu | – |
| V7 | Telefondan gönderilen ambulansın yeşil dalgası panelde ve telefonda | `presentation/video/7_panel_ve_telefon.mp4` (`make evidence` üretir) | Çalışan demo, ekran kaydı, 24.12.2026 | Slayt 15 |

## Grafikler

| No | Ne gösteriyor | Dosya | Kaynak | Kullanıldığı yer |
|---|---|---|---|---|
| F1 | Gerçek araç sayımları: sabah ve akşam | `presentation/figures/real_counts.png` (depoda) | İzBB Açık Veri, İZUM sayımları | Slayt 3 |
| F2 | Sayımların yıllara göre seyri | `presentation/figures/real_counts_trend.png` (depoda) | İzBB Açık Veri, İZUM sayımları | – |
| F3 | Günün saatine göre gerçek hızlar | `presentation/figures/real_speeds.png` (depoda) | İzBB Açık Veri | – |
| F4 | Gerçek trafik olayları | `presentation/figures/real_incidents.png` (depoda) | İzBB Açık Veri | – |
| F5 | Tekel kamerasında dakika dakika sayım ve kuyruk | `presentation/figures/real_camera.png` (depoda) | Kamera kayıtları, 2026-12-18 ve 2026-12-24 | – |
| F6 | İkiz, sabah sayımlarının altında kalıyor: hedef tutmadı | `simulation/validation/figures/v2_geh_scatter.png` (depoda) | izmir_twin_v2, tohum 3000–3004 | Slayt 5 |
| F7 | Kuyruklar gerçek yollarda geriye uzuyor | `simulation/validation/figures/v3_speedmap_pm_peak_100.png` (depoda) | izmir_twin_v3, tohum 3100; v3 v2'den iyi doğrulanmadı | – |
| F8 | Toplam gecikmenin değişimi, %95 güven aralığıyla | `presentation/figures/delay_vs_b0.png` (depoda) | Sonuçlar v2.0, tohum 1000–1011 | Slayt 18 |
| F9 | Adı bilinen yollarda yolculuk süresi | `presentation/figures/routes.png` (depoda) | Sonuçlar v2.0, tohum 1000–1011 | – |
| F10 | Ambulans süresi: hedef %50, ölçülen %45 | `presentation/figures/green_wave.png` (depoda) | Sonuçlar v2.0, tohum 1000–1011 | – |
| F11 | Algılama başarısı | `presentation/figures/detection_ap50.png` (depoda) | Open Images test fotoğrafları | – |
| F12 | Canlı model karanlıkta ve şiddetli yağmurda araçların çoğunu kaçırıyor | `edge/reports/detection/figures/weather_recall.png` (depoda) | 369 test fotoğrafı, hava koşulu görüntü işlemeyle eklendi | – |
| F13 | Algılama gecikmesi | `presentation/figures/edge_latency.png` (depoda) | Geliştirme bilgisayarı, Jetson değil | – |
| F14 | Hedeflerin karnesi | `presentation/figures/kpi_scorecard.png` (depoda) | Sonuçlar v2.0 | – |
| F15 | Algılayıcı arızasında ve farklı talepte kazanç | `presentation/figures/robustness.png` (depoda) | Sonuçlar v2.0 | Slayt 20 |
| F16 | Sistem mimarisi | `presentation/figures/system_architecture.png` (depoda) | docker-compose tanımı | Slayt 4 |
| F17 | Gecikme, yan sokaklar, CO₂ ve yakıt: kazanç ve bedel | `ai/reports/results_v3.0/figures/v3_0_gain_and_price_tr.png` (depoda) | Sonuçlar v3.0, tohum 1100–1111 | – |
| F18 | Pilot alanların karşılaştırması | `presentation/figures/areas_vs_b0.png` (depoda) | Simülasyon, tohum 1100–1111, varsayılan talep | Slayt 10 |
| F19 | Bütün senaryolarda gecikme | `ai/reports/results_v3.0/figures/v3_0_scenarios_tr.png` (depoda) | Sonuçlar v3.0, tohum 1100–1111 | – |
| F20 | Ambulans süresi ve mümkün olan en iyi | `ai/reports/results_v3.0/figures/v3_0_ambulance_tr.png` (depoda) | Sonuçlar v3.0, tohum 1100–1111 | – |
| F21 | Yedi kameradan otomatik sayım | `presentation/figures/real_cameras_new.png` (depoda) | Kamera kayıtları, 2026-12-24, onar dakika | Slayt 12 |

## Belgeler

| No | Ne gösteriyor | Dosya | Kaynak | Kullanıldığı yer |
|---|---|---|---|---|
| D1 | Türkçe sunum | `presentation/Izmir-Smart-Corridor.pptx` (depoda) | Sonuçlar v3.0 ve v2.0 | – |
| D2 | Rapor bölümü (İngilizce) | `docs/delivery/report_results.docx` (depoda) | Sonuçlar v3.0 ve v2.0 | – |
| D3 | Bütün tablolar, rapora yapıştırılabilir | `presentation/tables.docx` (depoda) | Sonuç ve doğrulama raporları | – |
| D4 | Demo akışı | `presentation/demo_script_tr.md` (depoda) | Elle yazıldı | – |
| D5 | Sıralama talebin kuruluşuna duyarlı | `docs/delivery/tuning_v3.md` (depoda) | Ayar tohumları 2000–2002, güven aralığı yok | – |
| D6 | Soru-cevap kâğıdı | `presentation/qa_tr.md` (depoda) | Sonuçlar v3.0 ve v2.0 | – |
