# Slide outline (11 slides)

Figures are in `presentation/figures/` (PNG for slides, SVG for print). Captions with source,
scenario and seeds: `figures/FIGURES.md`. Speaker notes are in Turkish. Every number comes from
`ai/reports/results_v1.0/REPORT.md` (simulation only).

| # | Title | Key message | Figure |
|---|---|---|---|
| 1 | Izmir Smart Corridor | AI signal control and an emergency green corridor for Alsancak–Konak, tested in a digital twin | – (team, university) |
| 2 | The problem | Fixed-time lights ignore traffic; ambulances lose minutes at red lights | – (corridor photo or map) |
| 3 | System | One safety layer between every decision and every light; simulation and testbench only | `system_architecture` |
| 4 | Digital twin | 24 real junctions from OSM, IZUM-calibrated demand; carries only part of the counted traffic | `twin_validation_flows` |
| 5 | Camera → twin | Tekel camera counts set the simulated demand, never a signal | `camera_twin_pipeline`, `tekel_lanes_map` |
| 6 | Learning controllers | DQN and IPPO learn on the twin; 0 safety violations | `learning_curves`, `safety_summary` |
| 7 | Results by scenario | Clear gain only in the morning peak; elsewhere no significant difference | `controllers_mean_waiting_time_s`, `peak_vs_fixed_time` |
| 8 | Green wave | −19.8 % at normal demand; ceiling 34 %, so 50 % is out of reach on this route | `greenwave_timespace`, `ev_transit_with_without` |
| 9 | Detection at the edge | Ambulances now detectable (AP50 0.85); 15.7 ms per frame on the laptop | `detection_ap50`, `edge_latency` |
| 10 | Scorecard | 1 met, 5 partial, 2 pending, stated honestly | `kpi_scorecard` |
| 11 | Limits and next steps | Twin capacity, field plans, more cameras, hardware and analysis by the team | – |

## Speaker notes (Türkçe)

**1. Izmir Smart Corridor.** "Projemiz Alsancak–Konak koridorundaki trafik ışıklarını yapay
zekâ ile yönetmek ve ambulanslar için yeşil koridor açmak. Bugün göstereceğim her şey
simülasyonda; gerçek bir ışığa komut göndermiyoruz." Ekibi kısaca tanıt (modül sahipleri).

**2. Problem.** "Bugünkü sabit zamanlı ışıklar trafiğe bakmıyor. Ambulans kırmızıda bekliyor.
Önerimizdeki hedefler: seyahat süresinde %30,6, beklemede %35,3, CO₂'de %20 azalma ve ambulansın
en az %50 daha hızlı geçmesi; sıfır güvenlik ihlali."

**3. Sistem.** "Karar veren yapay zekâ ile ışık arasında her zaman bir güvenlik katmanı var:
yeşil 10–60 s, sarı 3 s, tüm-kırmızı 1 s, çakışan yeşil asla. Denetleyiciler ve V2I vericileri
şimdilik simülatör; gerçek donanım Tolga'da. Kamera sadece gözlem yapıyor."

**4. Dijital ikiz.** "OpenStreetMap'ten 24 sinyalli kavşak; trafik IZUM sayımlarından. Dürüst
olmak gerekirse: model, kilitlenmeden sayılan trafiğin ancak dörtte biri ile yarısını
taşıyabiliyor ve sinyal planları tahmin. Bu yüzden sonuçlar modelde göreli sonuçlar."

**5. Kamera → ikiz.** "Tekel kamerasında araçları takip edip şerit başına sayıyoruz. Bu sayılar
sadece simülasyona kaç araç gireceğini belirliyor. Kamera hiçbir zaman bir ışığı seçmiyor; bunu
testlerle de kanıtlıyoruz. Belediye sunucusu için tek bağlantı ve zaman sınırı var. 18 Aralık
öğle oturumu (11 dk): iki şeritte saatte 344 ve 184 araç; ikiz ikinci şeritte 9 dilimin 7'sinde
GEH < 5, birincide 0/9 (IZUM profili orada zaten ~980 araç/sa taşıyor; kamera ekler, çıkaramaz)."
Kaynak: `simulation/scenarios/izmir_twin_v1/camera_calibrated_20261218_midday/calibration.json`.

**6. Öğrenen kontrolcüler.** "DQN ve IPPO ikizde eğitildi, her biri üç farklı tohumla.
Değerlendirmede tohum seçmedik, üçünün ortalamasını raporluyoruz. 400 değerlendirme koşusunda
sıfır güvenlik ihlali."

**7. Senaryolara göre sonuçlar.** "Sabah zirvesinde DQN beklemeyi %12,4, IPPO %15,5 azaltıyor;
istatistiksel olarak net. Ama akşam zirvesinde, normal ve yoğun talepte fark anlamlı değil.
Yani yapay zekâ her durumda kazandırmıyor; bunu saklamıyoruz."

**8. Yeşil dalga.** "Ambulans normal talepte %19,8, yoğun talepte %23,2 daha hızlı. Hedef
%50'ydi. Tavanı da ölçtük: boş yolda bütün ışıklar yeşilken bile ambulans en fazla %34 daha hızlı
olabiliyor. Yani %50'yi bu rotada sadece ışıklarla almak mümkün değil."

**9. Kenar tespit.** "Hazır modeller ambulansı tanımıyordu; ince ayarla AP50 0,85'e çıktı. Bedeli:
otomobilde 0,59'dan 0,50'ye düşüş. İtfaiye için veri yok. Gecikme dizüstünde 15,7 ms; Jetson
henüz ölçülmedi."

**10. Sonuç kartı.** "Bir hedef tam tuttu: güvenlik. Beşi kısmen: yön doğru ve istatistiksel
olarak net ama hedefin altında. İkisi arkadaşlarımızda devam ediyor: arıza güvenliği (Tolga),
kuyruk analizi ve maliyet (Ayça)."

**11. Sınırlar ve sonraki adımlar.** "Önce ikizin kavşak kapasitesi, sonra gerçek sinyal planları
ve daha fazla kamera. Donanımlı test (Tolga) ve maliyet analizi (Ayça). Teşekkürler; sorular?"
Ardından canlı demoya geç (`demo_script_tr.md`).
