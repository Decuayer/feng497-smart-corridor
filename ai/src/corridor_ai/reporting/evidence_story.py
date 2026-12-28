"""The slides themselves (Turkish), in the order of the talk. Results come in through `R`."""

# ruff: noqa: E501  (slide text)

from __future__ import annotations

import json

from corridor_ai.reporting.evidence_deck import FIG, KPI, STATUS, STRATEGY, TC, Final, H, W, pct, tr

PM, AM, S1 = "pm_peak_100", "am_peak_100", "s1_acyclic"
AREAS = FIG.parents[1] / "shared" / "contracts" / "registry" / "area_results.json"
EVE, SEL = (
    "pm_normal",
    "s3_select",
)  # results v3.0: the corrected evening, the learned choice of lights
GREEN, GREY, AMBER, RED = TC.ACCENT_1, TC.ACCENT_2, TC.ACCENT_3, TC.ACCENT_4


def slides(d, R) -> None:
    F = Final()
    s1 = R.vs(PM, S1)
    runs, crit = tr(R.meta["runs"] + F.meta["runs"]), tr(R.meta["critical_vehicles"])
    final_peaks = [("Sabah zirvesi", AM), ("Akşam zirvesi", EVE)]

    # 1
    s = d.slide("İzmir Akıllı Koridor", "Sorumuz basit: Alsancak–Konak'taki sıkışıklığa trafik ışıklarıyla ne yapılabilir, ne yapılamaz? Bugün göstereceğim her sonuç simülasyondan geliyor. Hiçbir gerçek ışığa komut göndermiyoruz.\nEkibi tanıt: Öykü simülasyon, Demir yapay zekâ ve entegrasyon, Ario arka uç, panel ve mobil, Efe kamera, Tolga donanım, Ayça analiz.", dark=True)  # fmt: skip
    t = s.shapes.title
    d._box(t, 0.6, 2.0, 5.6, 1.6)
    for r in t.text_frame.paragraphs[0].runs:
        r.font.size = d_pt(46)
    d.text(
        s,
        0.6,
        3.75,
        5.4,
        1.2,
        "Alsancak–Konak'ta sıkışıklığa ışıklarla ne yapılabilir?",
        size=22,
        color=TC.BACKGROUND_1,
    )
    d.text(
        s,
        0.6,
        5.9,
        5.4,
        0.9,
        [
            "FENG 497 bitirme projesi, İzmir Ekonomi Üniversitesi",
            "Öykü Doğa Dabak · Demir Cücü · Ario Bashiri · Nihat Efe Kargı · Tolga Uçar · Ayça Avcı",
        ],
        size=13,
        color=TC.BACKGROUND_2,
    )
    d.picture(
        s,
        FIG / "poster_1_alsancak_aksam_sikisikligi.png",
        6.6,
        1.3,
        6.2,
        4.9,
        "Simülasyondan yakın plan: Alsancak'ta akşam kuyruğu",
    )

    # 2
    s = d.slide(
        "Aşırı yükte Alsancak'a sokakların taşıyabileceğinden fazla araç geliyor",
        f"Ağda yaklaşık {crit} araçtan sonra eklenen her araç, geçen araç sayısını azaltıyor. Bugünkü planlarla akşam, baktığımız 90 dakikanın {tr(R.mean(PM, 'b0', 'above_critical'))} dakikası bu sınırın üzerinde. Videoyu oynat: tek bir koşu, araç düzeyinde.",
        R.source,
    )
    d.video(
        s, "1_alsancak_aksam_sikisikligi.mp4", 0.6, 1.6, 7.9, "Video: Alsancak akşam sıkışıklığı"
    )
    d.stat(
        s,
        8.9,
        1.6,
        3.8,
        f"{tr(R.mean(PM, 'b0', 'above_critical'))} / 90 dk",
        f"ağ kritik yükün ({crit} araç) üzerinde",
    )
    d.stat(
        s,
        8.9,
        3.35,
        3.8,
        f"{tr(R.mean(PM, 'b0', 'max_queue'))} m",
        "pilot kavşaklarda en uzun şerit kuyruğu",
        AMBER,
    )
    d.stat(
        s,
        8.9,
        5.1,
        3.8,
        f"{tr(R.mean(PM, 'b0', 'unserved'))} araç",
        "süre sonunda hâlâ içeride ya da girememiş",
        RED,
    )

    # 3
    facts = json.loads((FIG / "real_data.json").read_text("utf-8"))
    s = d.slide(
        "Talebi belediyenin gerçek sayımlarına dayandırdık",
        "Bu slayttaki sayılar ölçüm, simülasyon değil. Bölge içinde yalnızca sabah sayımı yayımlanıyor. Akşam için Anadolu Caddesi'nin sabah/akşam oranını kullanıyoruz. Bu oranı incelerken kendi hatamızı bulduk: ayrıntı bir sonraki slaytta.",
        facts["real_counts"].split("Kaynak:")[1].join(["Kaynak:", ""]),
    )
    d.picture(s, FIG / "real_counts.png", 0.6, 1.5, 12.1, 3.75, "Gerçek araç sayımları")
    d.text(
        s,
        0.6,
        5.45,
        12.1,
        1.3,
        [
            "- Hafta içi, 2024'ten bugüne; çubuklar medyan, ince çizgiler çeyrekler.",
            "- Bölge içinde akşam sayımı yayımlanmıyor. Bu, çalışmanın en önemli veri eksiği.",
        ],
        size=16,
    )

    # 4
    s = d.slide(
        "Her karar ile ışık arasında bir güvenlik katmanı var",
        "Yeşil 10–60 saniye, sarı 3, tüm-kırmızı 1, çakışan yeşil asla. Bu sınırlar yapay zekâdan bağımsız uygulanıyor. Kamera hiçbir zaman ışık seçmez, yalnızca simülasyona kaç araç gireceğini söyler.",
        "Mimari depodaki docker-compose tanımından çizildi; ESP32 ve V2I tarafı benzetici",
    )
    d.picture(s, FIG / "system_architecture.png", 0.6, 1.5, 8.6, 5.2, "Sistem mimarisi")
    d.card(s, 9.5, 1.6, 3.2, 1.55, "10–60 s yeşil", "3 s sarı, 1 s tüm-kırmızı")
    d.card(s, 9.5, 3.35, 3.2, 1.55, "0 ihlal", f"{runs} değerlendirme koşusunda")
    d.card(s, 9.5, 5.1, 3.2, 1.55, "Yalnızca test", "Gerçek ışığa komut yok")

    # 5
    s = d.slide(
        "Dijital ikiz kilitlenmeyi gösteriyor ama kusursuz bir kopya değil",
        f"Sokaklar OpenStreetMap'ten. GEH hedefi zirvelerde tutmuyor. Bu yüzden stratejileri birbiriyle karşılaştırıyoruz; İzmir'de şu kadar dakika kazanılır demiyoruz.\nKendi bulduğumuz iki hata: akşam katsayısı 1,14 değil 0,85 olmalıydı, yani buradaki 'akşam %100' sayılan yollarda yaklaşık %134 yük demek. Ayrıca akşam talebinin %25'i üç kavşağın içinde bitiyor. Üçüncü bir zayıflık: trafiği bugünkü planların kapasitesine göre dağıtmıştık. Bu varsayım olmadan max-pressure sabah {pct(F.vs('am_peak_100_planfree', S1)['pct'])}, aşırı yükte {pct(F.vs('pm_peak_100_planfree', S1)['pct'])} getiriyor; B1'in sabah kazancı ise belirgin olmaktan çıkıyor. Yeni ikiz v3'te ise sıralama bu varsayıma göre tersine dönüyor, bu yüzden v3'ü sıralama için kullanmıyoruz.",
        "Kaynak: simulation/validation/REPORT_v2.md, docs/presentation/gap_register.md (G29, G30)",
    )
    d.table(
        s,
        0.6,
        1.6,
        [3.6, 1.7, 1.5],
        [
            ["Doğrulama (GEH < 5, hedef %85)", "Ölçülen", "Durum"],
            ["Sabah zirvesi", "%38", "tutmadı"],
            ["Akşam, aşırı yük", "%0", "tutmadı"],
            ["Zirve dışı", "%88", "tuttu"],
        ],
        {"tuttu": GREEN, "tutmadı": RED},
        row_h=0.5,
    )
    d.text(
        s, 0.6, 3.95, 6.6, 0.4, "Kendi bulduğumuz zayıflıklar", size=18, bold=True, color=TC.TEXT_2
    )
    d.text(
        s,
        0.6,
        4.45,
        6.6,
        2.3,
        [
            "- Akşam katsayısı 1,14 yerine 0,85 olmalıydı. Son sonuçlar doğru katsayıyla; eskisi “aşırı yük” adıyla duruyor.",
            "- Akşam talebinin %25'i üç kavşağın içinde bitiyor.",
            f"- Trafik, bugünkü planlara göre dağıtılmıştı. Bu varsayım olmadan S1 sabah yine kazanıyor ({pct(F.vs('am_peak_100_planfree', S1)['pct'])}), B1'in kazancı belirgin değil.",
        ],
        size=16,
    )
    d.picture(
        s, FIG / "v2_geh_scatter.png", 7.6, 1.5, 5.1, 5.2, "Sayılan ve simülasyonda geçen araç"
    )

    # 6
    s = d.slide(
        "Yeşil yanıyor ama öndeki sokak dolu olduğu için boşa gidiyor",
        "Işıklar kapasite yaratmaz; kimin nerede bekleyeceğine karar verir. Haritadaki kırmızı noktalar, yeşilin öndeki dolu sokak yüzünden boşa gittiği ışıklar.",
        R.source,
    )
    d.picture(
        s,
        FIG / "spillback_map.png",
        0.6,
        1.5,
        12.1,
        4.0,
        "Yeşili dolu sokak yüzünden boşa giden ışıklar",
    )
    d.text(
        s,
        0.6,
        5.75,
        12.1,
        1.0,
        [
            [
                (f"{tr(R.mean(PM, 'b0', 'spillback'), 1)} saat ", {"b": True, "c": RED, "s": 24}),
                (
                    f"yeşil, akşam aşırı yükünde bütün ışıklarda toplam olarak boşa gidiyor. Yeniden ayarlanan planlarla {less(R.vs(PM, 'b1', 'spillback')['pct'])}, max-pressure ile {less(R.vs(PM, S1, 'spillback')['pct'])}.",
                    {"s": 18},
                ),
            ]
        ],
    )

    # 7
    order = [SEL, S1, "b1", "s1_fair"]
    s = d.slide(
        "Hangi ışığın uyarlanacağını öğrenmek en çok gecikmeyi azalttı",
        f"Düzeltilmiş taleple, 12 yeni tohumda. S3-seçim ışıkların bir kısmını kuyruğa bakan kurala, kalanını sabit plana bırakıyor; hangisi olacağını öğreniyor. Sabah {pct(F.vs(AM, SEL)['pct'])}, akşam {pct(F.vs(EVE, SEL)['pct'])}. Sabah hem B1'i hem max-pressure'ı belirgin geçiyor; akşam aradaki fark belirgin değil. Doğrudan ışık yöneten derin öğrenme yöntemleri ise önceki değerlendirmede kaybetti: yedek slaytta. B1'in akşam kazancı da belirgin değil.",
        F.source,
    )
    for i, (label, sc) in enumerate(final_peaks):
        rows = [F.vs(sc, k) for k in order]
        d.bars(
            s,
            0.6 + 6.2 * i,
            1.5,
            5.9,
            5.3,
            [
                f"{STRATEGY[k]}  {pct(r['pct'], 1)}{'' if r['verdict'] == 'better' else ', belirgin değil'}"
                for k, r in zip(order, rows, strict=True)
            ],
            [("Gecikme", [r["pct"] for r in rows], [r["pct_ci95"] for r in rows], GREEN)],
            "pct",
            f"{label}: toplam gecikmedeki değişim",
            highlight=0,
            labels=False,
            axis=(-24, 12),
        )

    # 8
    s = d.slide(
        "Aynı trafik, iki yönetim: önce ve sonra",
        "Aynı araçlar, aynı tohum. Solda bugünkü planlar (varsayım), sağda max-pressure. Bu tek bir koşu, yani bir örnek. Kanıt, tohumlar üzerindeki ortalamalar. Buradaki trafik akşam aşırı yükü. Yakın planlarda kaybedenler de görünüyor: Basmane'de ve Çankaya'da bazı kollar daha uzun bekliyor.",
        R.source,
    )
    d.video(s, "2_once_sonra.mp4", 0.6, 1.55, 8.6, "Video: önce ve sonra")
    d.stat(
        s,
        9.6,
        1.7,
        3.2,
        pct(s1["pct"]),
        f"toplam gecikme, akşam aşırı yükü (±{tr(s1['pct_ci95'], 1)} puan)",
    )
    d.stat(s, 9.6, 3.5, 3.2, pct(R.vs(PM, S1, "throughput")["pct"]), "varışını tamamlayan araç")
    d.stat(s, 9.6, 5.1, 3.2, pct(R.vs(PM, S1, "co2")["pct"]), "CO₂ (g/km)")

    # 9
    side = {
        k: [F.mean(sc, k, "side_street") for _, sc in final_peaks] for k in ("b0", "b1", S1, SEL)
    }
    s = d.slide(
        "Max-pressure yan sokakları bekletiyor, öğrenen seçim bekletmiyor",
        f"En yavaş yan sokak araçları max-pressure ile sabah {tr(side['b0'][0])} saniye yerine {tr(side[S1][0])}, akşam {tr(side['b0'][1])} yerine {tr(side[S1][1])} saniye bekliyor. S3-seçim ile sabah {tr(side[SEL][0])}, akşam {tr(side[SEL][1])} saniye. Bunu düzeltsin diye yaptığımız adil sürüm ise kazancı da götürdü; başarısız bir deneme olarak raporda duruyor.",
        F.source.replace(" · çubuklar: %95 güven aralığı", ""),
    )
    d.bars(
        s,
        0.6,
        1.5,
        7.9,
        5.3,
        [label for label, _ in final_peaks],
        [
            ("Bugünkü planlar", side["b0"], None, GREY),
            ("B1", side["b1"], None, TC.ACCENT_5),
            ("S1", side[S1], None, AMBER),
            ("S3-seçim", side[SEL], None, GREEN),
        ],
        title="Yan sokaklarda en yavaş %5'in sınırı: araç başına gecikme (saniye)",
        legend=True,
    )
    d.card(
        s,
        8.9,
        1.7,
        3.8,
        2.3,
        "Öğrenen seçim, ama",
        "Üç eğitim farklı ışıklar seçti: 38 ışığın yalnız 8'i ortak. Bozuk algılayıcıyla denenmedi.",
    )
    d.card(
        s,
        8.9,
        4.3,
        3.8,
        2.3,
        "B1: en düşük risk",
        "Yeni donanım gerekmiyor. Zirve dışında bugünkü planlardan kötü, yalnız zirvede kullanılmalı.",
    )

    # 10
    areas = json.loads(AREAS.read_text("utf-8"))["areas"]

    def area(name: str, st: str, hour: str = AM) -> str:
        c = areas[name]["scenarios"][hour]["strategies"][st]["total_delay_veh_h"]
        return pct(c["change_pct"])

    s = d.slide(
        "Aynı yöntem bir pilot alanda işe yarıyor, diğerinde yaramıyor",
        f"Yeşilyurt–Köstence'de max-pressure sabah gecikmeyi {area('yesilyurt_kostence', S1)}, B1 {area('yesilyurt_kostence', 'b1')} değiştiriyor. Konak güneybatısında ise max-pressure {area('konak_south_west', S1)} ile çok daha kötü, B1 de iyileştirmiyor: kuyruk haritanın kenarına 236 metrede dayanıyor. Yani yöntem kopyala-yapıştır taşınmıyor, her alan önce denenmeli.",
        "Simülasyon, trafik varsayım · izmir_pilot_a ve izmir_pilot_b · 12 test tohumu (1100–1111) · çizgiler: %95 güven aralığı",
    )
    d.picture(s, FIG / "areas_vs_b0.png", 0.6, 1.45, 12.1, 4.3, "İki pilot alanın karşılaştırması")
    d.text(
        s,
        0.6,
        5.95,
        12.1,
        0.8,
        [
            "- Bu alanlarda sayım yok, trafik varsayım. Yöntemin taşınıp taşınmadığını sınadık; kazanç tahmini değil.",
        ],
        size=16,
    )

    # 11
    w_am, w_pm, tuned = F.ev(AM, "wave"), F.ev(EVE, "wave"), F.ev(EVE, "tuned")
    s = d.slide(
        "Yeşil dalga ambulansın yolunu neredeyse yarıya indiriyor",
        f"Bugünkü planlarla sabah {tr(w_am['base_s'])} saniyeden {tr(w_am['time_s'])} saniyeye. Hedef %50 idi, tutmadı. Yol boşken bile kazanç en çok {pct(-abs(w_am['ceiling_pct']))} olurdu. Dalgayı daha erken açmayı da denedik: akşam {tr(w_pm['time_s'] - tuned['time_s'])} saniye daha kazandırdı ama diğer trafiğin gecikmesini {pct(tuned['delay_all_traffic']['pct'])} artırdı. Bu yüzden kullanmıyoruz.",
        F.source,
    )
    d.video(
        s,
        "3_ambulans_yesil_dalga.mp4",
        0.6,
        1.55,
        8.6,
        "Video: ambulans, yeşil dalga olmadan ve yeşil dalgayla (akşam aşırı yükü)",
    )
    d.stat(s, 9.6, 1.7, 3.2, pct(w_am["change"]["pct"]), "sabah yolculuk süresi (hedef −%50)")
    d.stat(s, 9.6, 3.5, 3.2, pct(w_pm["change"]["pct"]), "akşam yolculuk süresi (hedef −%50)")
    d.stat(
        s,
        9.6,
        5.1,
        3.2,
        f"{tr(w_am['base_s'])} → {tr(w_am['time_s'])} s",
        "sabah, Konak Pier → Alsancak Garı",
        TC.TEXT_2,
    )

    # 12
    flows = FIG.parents[1] / "edge" / "reports" / "flows"
    peak, five = (json.loads((flows / f).read_text("utf-8"))["all"]
                  for f in ("accuracy_peak.json", "accuracy_new_cameras.json"))  # fmt: skip
    s = d.slide(
        "Sekiz gerçek kamera trafiği sayıyor, ışıkları yönetmiyor",
        f"24 Aralık sabahı Talatpaşa'da 44 dakika, yedi kamerada onar dakika kayıt aldık. Elle sayımla karşılaştırdık: zirvede araçların %{tr(100 * peak['recall'])} kadarı yakalanıyor, ama çizgide bekleyenler iki kez sayılabildiği için toplam %{tr(peak['count_error_pct'])} fazla çıkıyor. 18 Aralık öğle kaydında yakalama %71 idi; canlı çalışan küçük model yalnızca %46'sını buluyor. Elle sayımı yapay zekâ asistanı yaptı, bir kişinin tekrarlaması gerekiyor. Görüntü depoya girmiyor.",
        "Kaynak: edge/reports/flows, kayıtlar 24.12.2026; elle sayım yapay zekâ asistanından, kişi kontrolü bekliyor",
    )
    d.picture(s, FIG / "real_cameras_new.png", 0.6, 1.5, 7.4, 5.3, "Yedi kameradan otomatik sayım")
    d.stat(s, 8.4, 1.6, 4.3, f"%{tr(100 * peak['recall'])}", "Tekel, sabah zirvesi: yakalanan araç (toplam %" + f"{tr(peak['count_error_pct'])} fazla)")  # fmt: skip
    d.stat(s, 8.4, 3.3, 4.3, f"%{tr(100 * five['recall'])}", "diğer yedi kameranın altısında, birer dakikada yakalanan araç")  # fmt: skip
    d.text(
        s,
        8.4,
        5.1,
        4.3,
        1.6,
        [
            "- Yalnızca hafta içi 09:00–17:00, tek bağlantı",
            "- Depoda görüntü ve yayın adresi yok",
            "- Kamera verisi ışık kararına girmez",
        ],
        size=16,
    )

    # 13
    rows = [["Hedef (proje önerisi)", "Hedeflenen", "Ölçülen (S1, aşırı yük)", "Durum"]]
    for c in R.r["scorecard"]:
        got = (
            c.get("measured_text", "")
            .replace(".", ",")
            .replace("p95 15,7 to 19,8 ms, by runtime", "p95 15,7–19,8 ms (geliştirme bilgisayarı)")
        )
        if "measured_pct" in c:
            got = f"{pct(c['measured_pct'], 1)} (±{tr(c['ci95_pct'], 1)})"
        elif "measured" in c:
            got = f"{tr(c['measured'] + F.r['safety_violations'])} ({runs} koşu)"
        target = {
            "under 85 ms": "< 85 ms",
            "under 35 ms": "< 35 ms",
            "analysis report": "analiz raporu",
            "0": "0",
        }.get(c["target"]) or pct(c["target_pct"], 0)
        rows.append(
            [KPI[c["kpi"]], target, got or f"– ({c['owner'].split(' ')[0]})", STATUS[c["status"]]]
        )
    s = d.slide(
        "Karne: güvenlik tuttu, kazançlar hedefin altında",
        "Bu karne v2.0 değerlendirmesinden, akşam aşırı yükü için. Tutmayan hedefleri de olduğu gibi gösteriyoruz. Kavşaklardaki bekleme arttı, yani tutmadı. Kamera modelinin gecikmesi geliştirme bilgisayarında ölçüldü; Jetson üzerinde henüz ölçülmedi. Arıza güvenliği Tolga'da, kuyruk analizi ve maliyet Ayça'da sürüyor.",
        R.source.replace("çubuklar", "±"),
    )
    d.table(
        s,
        0.6,
        1.55,
        [4.6, 1.9, 4.0, 1.6],
        rows,
        {"tuttu": GREEN, "kısmen": AMBER, "tutmadı": RED, "bekliyor": TC.ACCENT_6},
        size=15,
        row_h=0.56,
    )

    # 14
    s = d.slide(
        "Önerimiz: önce veri, sonra planlar, en son uyarlamalı kontrol",
        "Önce ölçüm. Sonra yalnızca zirveler için yeniden ayarlanan sabit planlar. Uyarlamalı kontrol en az dört hafta gölge modunda, sonra operatör gözetiminde bir iki kavşakta: bir gün bugünkü plan, bir gün yenisi. Tek bir güvenlik ihlalinde yerel plana dönülür.",
        "Ayrıntı: presentation/recommendation_tr.md",
    )
    steps = [("Ölçün", "Gerçek sinyal planları ve bölge içinde akşam sayımı. Bugün ikisi de elimizde yok."),
             ("Planları yenileyin", f"Yalnız zirvede B1: sabah gecikme {less(F.vs(AM, 'b1')['pct'])}, akşam fark belirgin değil. Yeni donanım gerekmez."),
             ("Sokağı düzenleyin", "Otobüs cepleri ve Çankaya'da sola dönüş yasağı için saha kararı."),
             ("Gözetimli deneyin", "S1 ve S3-seçim önce gölgede ve arıza testinde, sonra bir iki kavşakta.")]  # fmt: skip
    for i, (a, b) in enumerate(steps):
        d.card(s, 0.6 + i * 3.08, 2.0, 2.86, 3.3, a, b, str(i + 1))

    # 15
    s = d.slide(
        "Canlı gösterim",
        "Akış demo_script_tr.md dosyasında, her adımın yedeğiyle. Sunumdan 30 dakika önce make demo ve make demo-check. Bir şey bozulursa videolar bu dosyanın yanında.",
        dark=True,
    )
    for i, (a, b) in enumerate(
        [
            ("Önce ve sonra", "Aynı trafik, iki yönetim, yan yana"),
            ("Canlı kontrol", "Strateji değiştir, şerit kapat, etkisini izle"),
            ("Telefondan ambulans", "Mobil uygulamadan çağrı, panelde yeşil dalga"),
            ("Sonuçlar", "Bütün seçenekler, güven aralıklarıyla"),
        ]
    ):
        d.card(s, 0.6 + (i % 2) * 6.15, 1.8 + (i // 2) * 2.4, 5.95, 2.1, a, b)

    backup(d, R)


def less(x: float) -> str:
    return f"%{tr(abs(x))} daha {'az' if x < 0 else 'çok'}"


def d_pt(n):
    from pptx.util import Pt

    return Pt(n)


def backup(d, R) -> None:
    def qa(q: str, paras: list[str], fig: str | None, notes: str, src: str = R.source) -> None:
        s = d.slide(q, f"Yedek slayt. {notes}", src)
        d.text(s, 0.6, 1.7, 5.6 if fig else W - 1.2, H - 2.6, [f"- {p}" for p in paras], size=18)
        if fig:
            d.picture(s, FIG / fig, 6.6, 1.5, 6.1, 5.3, q)

    F = Final()
    peaks = [("Akşam, aşırı yük", PM), ("Sabah zirvesi", AM)]
    pk = ["b1", "b1|street_package", S1, f"{S1}|street_package"]
    names = ["B1", "B1 + sokak düzenlemesi", "S1", "S1 + sokak düzenlemesi"]
    s = d.slide(
        "Yedek: İki sokak düzenlemesi kazancı büyütüyor",
        "Yedek slayt. Sonuçlar v2.0; akşam burada aşırı yük. Otobüs cepleri ve Çankaya'da Gazi Osman Paşa Bulvarı'ndan sola dönüş yasağı. Bütün ceplerin yapılabildiğini varsaydık, yani bu bir üst sınır. Karar belediyenin.",
        R.source,
    )
    d.bars(
        s,
        0.6,
        1.5,
        7.9,
        5.3,
        names,
        [
            (lb, [R.vs(sc, k)["pct"] for k in pk], [R.vs(sc, k)["pct_ci95"] for k in pk], c)
            for (lb, sc), c in zip(peaks, (GREEN, TC.ACCENT_5), strict=True)
        ],
        "pct",
        "Toplam gecikmedeki değişim, bugünkü planlara göre",
        legend=True,
    )
    d.card(
        s,
        8.9,
        1.7,
        3.8,
        2.3,
        "Otobüs cepleri",
        "Otobüs durduğunda şerit kapanmıyor. Kaldırım işi gerekir.",
    )
    d.card(
        s,
        8.9,
        4.3,
        3.8,
        2.3,
        "Sola dönüş yasağı",
        "Çankaya'da Gazi Osman Paşa Blv.'dan. Sola dönenler dolaşır.",
    )

    best = min(("s2_dqn", "s2_ippo", "s3"), key=lambda k: R.mean(PM, k, "delay"))
    qa(
        "Yedek: Bu gerçek mi?",
        [
            "Sokaklar gerçek (OpenStreetMap), sabah talebi belediyenin sayımlarından.",
            "Trafik, araçlar ve sonuçlar simülasyon. Sahada hiçbir şey ölçülmedi.",
            "Bugünkü sinyal planları varsayım; gerçek planları belediyeden istiyoruz.",
            "Bu yüzden yalnızca stratejileri birbiriyle karşılaştırıyoruz.",
        ],
        "accumulation.png",
        "Soru: Bu ağ gerçek mi?",
        "Kaynak: simulation/validation/REPORT_v2.md",
    )
    qa(
        "Yedek: Yapay zekâ işe yaradı mı?",
        [
            f"Işığı doğrudan yöneten öğrenme kaybetti: en iyisi ({STRATEGY[best]}) aşırı yükte {pct(R.vs(PM, best)['pct'])}, sabah {pct(R.vs(AM, best)['pct'])}.",
            f"Hangi ışığın uyarlanacağını seçen öğrenme kazandı: sabah {pct(F.vs(AM, SEL)['pct'])}, akşam {pct(F.vs(EVE, SEL)['pct'])}.",
            "Fark: karar anında ışığı yine açıklanabilir bir kural ya da sabit plan yönetiyor.",
            "Eksikler: eğitimler farklı ışıklar seçiyor ve arıza testi yapılmadı.",
        ],
        "delay_vs_b0.png",
        "Soru: Yapay zekâ ne kattı? Grafik v2.0 değerlendirmesinden.",
        "Kaynak: ai/reports/results_v2.0 (grafik), ai/reports/results_v3.0",
    )
    qa(
        "Yedek: Hangi kameralar canlı?",
        [
            "Gösterimde canlı kamera yok: belediye sunucusuna yalnızca hafta içi 09:00–17:00 arasında, tek bağlantıyla bağlanıyoruz.",
            "Panelde dokuz kameranın gerçek kaydından sayılar, tarihi ve saatiyle oynar; Tepecik'in sayımı güvenilir değil.",
            "Diğer kamera kutuları sentetik ve öyle etiketli.",
        ],
        "tekel_lanes_map.png",
        "Soru: Kameralar canlı mı?",
        "Kaynak: ADR 0007, ADR 0008",
    )
    qa(
        "Yedek: Algılayıcılar bozulursa?",
        [
            "Talep, gürültü, sapma ve bozuk algılayıcı denemeleri S1 ile yapıldı.",
            f"Algılayıcıların %10'u susunca kazanç belirgin değil; %30'u susunca sabah gecikmesi {pct(next(x for x in F.r['robustness'] if x['case'] == 'dropout30')['vs_b0']['pct'])}.",
            "S3-seçim aynı algılayıcılara bağlı ve arızayla denenmedi.",
            "Merkez bağlantısı koparsa ışıklar yerel Webster planına döner.",
        ],
        "robustness.png",
        "Soru: Arızada ne oluyor?",
    )
    qa(
        "Yedek: Maliyet ve donanım nerede?",
        [
            "Kuyruk teorisi, sahadan Webster ve CAPEX/OPEX: Ayça, sürüyor.",
            "ESP32 kartı, kilitleme ve 35 ms altı tepki ölçümü: Tolga, sürüyor.",
            "Karnede ikisi de “bekliyor” olarak duruyor; tahminle doldurmadık.",
        ],
        None,
        "Soru: Maliyet ne kadar?",
        "Kaynak: karne, ai/reports/results_v2.0/results.json",
    )
