# Slide outline (12 slides)

Figures are in `presentation/figures/` (PNG for slides, SVG for print), videos in `presentation/video/`.
Captions with source, scenario and seeds: `figures/FIGURES.md`. Speaker notes are in Turkish. Every number
comes from `ai/reports/results_v2.0/REPORT.md` or the twin's validation report (simulation only).

| # | Title | Key message | Figure |
|---|---|---|---|
| 1 | Izmir Smart Corridor | What can signals do about the jam in Alsancak–Konak? Tested in a digital twin | – (team, university) |
| 2 | The problem | In the peaks more cars want in than the streets can serve | `accumulation` |
| 3 | System | One safety layer between every decision and every light; simulation and testbench only | `system_architecture` |
| 4 | Digital twin v2 | Full peak demand and real jams; not every accuracy target is met | `v2_mfd`, `v2_geh_scatter` |
| 5 | Diagnosis | Full streets block the junctions behind them; signals do not create capacity | `spillback_map` |
| 6 | Options | Better fixed plans, adaptive rules, learning, gating, street works: all on the same 12 seeds | `delay_vs_b0`, `throughput_vs_b0` |
| 7 | Before and after | The same traffic under today's assumed plans and under the package | `replay_side_by_side.mp4` |
| 8 | The price | Side streets wait longer under max-pressure; B1 is the alternative | `routes`, `los_pm_peak_100` |
| 9 | Street works | Bus bays and one turn ban add to the signals | `measures_vs_b0` |
| 10 | Ambulance | The green wave and its ceiling on these streets | `green_wave`, `greenwave_timespace` |
| 11 | Scorecard | Met, partial, not met and pending, stated as measured | `kpi_scorecard` |
| 12 | Recommendation | Data, shadow mode, supervised pilot, scale-up; with rollback rules | – |

## Speaker notes (Türkçe)

**1. Izmir Smart Corridor.** "Sorumuz basit: Alsancak–Konak'taki sıkışıklığa ışıklarla ne yapılabilir? Bugün
göstereceğim her şey simülasyonda; gerçek bir ışığa komut göndermiyoruz." Ekibi tanıt.

**2. Problem.** "Ağda yaklaşık 2.150 araçtan sonra her yeni araç, geçen araç sayısını azaltıyor. Bugünkü planlarla akşam, baktığımız 90 dakikanın 66'sı bu sınırın üzerinde geçiyor."

**3. Sistem.** "Karar ile ışık arasında her zaman bir güvenlik katmanı var: yeşil 10–60 s, sarı 3 s,
tüm-kırmızı 1 s, çakışan yeşil asla. Kamera hiçbir zaman ışık seçmez."

**4. Dijital ikiz.** "Sabah sayımlarının tamamı, akşam için aynı sayımların 1,14 katı. Bu
katsayının yanlış olduğunu sonradan bulduk, doğrusu 0,85: akşam sonuçları bir aşırı yük senaryosudur. Sokaklar sabah sayılan
araçların %87–89'unu geçirebiliyor. GEH hedefi zirvelerde tutmuyor: sabah %38, akşam %0, hedef %85. Bu
yüzden stratejileri birbiriyle karşılaştırıyoruz, İzmir için mutlak dakika söylemiyoruz."

**5. Teşhis.** "Yeşil yanıyor ama öndeki sokak dolu: yeşil boşa gidiyor. Işıklar kapasite yaratmaz; kimin
nerede bekleyeceğine karar verir."

**6. Seçenekler.** "Max-pressure toplam gecikmeyi akşam %24, sabah %10 azalttı. Yalnızca sabit planları yeniden ayarlamak bile %18 ve %9 kazandırdı. Öğrenen yöntemler burada kazanmadı; bunu saklamıyoruz."

**7. Önce ve sonra.** "Aynı trafik, aynı tohum. Tek koşu, yani bir örnek; kanıt bir önceki slayttaki 12 tohum."

**8. Bedeli.** "S1 ile en kötü yan sokaklarda gecikme 334 saniyeden 567 saniyeye, Basmane'de 57'den 131'e çıkıyor. Sabah B1'den belirgin biçimde iyi değil. Bunu istemeyen şehir B1 ile devam eder."

**9. Sokak önlemleri.** "S1 ile birlikte akşam −%32, sabah −%31; B1 ile −%27 ve −%25. Bunlar saha kararı ister; otobüs ceplerinin hepsinin yapılabildiğini
varsaydık, yani üst sınır."

**10. Ambulans.** "Yeşil dalga akşam yolculuğu 583 saniyeden 318'e indiriyor: −%45. Hedef %50 idi, tutmadı. Bu sokaklarda mümkün olan en çok %52."

**11. Sonuç kartı.** "Güvenlik ihlali 0: tuttu. Yolculuk süresi, CO₂, ambulans: doğru yönde ama hedefin altında. Kavşaklardaki bekleme: tutmadı. Arıza güvenliği Tolga'da, kuyruk analizi ve maliyet Ayça'da sürüyor."

**12. Öneri.** "Önce veri, sonra en az dört hafta gölge modu, sonra operatör eşliğinde bir iki kavşakta pilot:
bir gün bugünkü plan, bir gün yenisi. Tek bir güvenlik ihlalinde yerel plana dönülür. Teşekkürler."
Ardından canlı demo (`demo_script_tr.md`).
