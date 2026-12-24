"""The slides themselves (Turkish), in the order of the talk. Results come in through `R`."""

# ruff: noqa: E501  (slide text)

from __future__ import annotations

import json

from corridor_ai.reporting.evidence_deck import FIG, KPI, STATUS, STRATEGY, TC, H, W, pct, tr

PM, AM, S1 = "pm_peak_100", "am_peak_100", "s1_acyclic"
GREEN, GREY, AMBER, RED = TC.ACCENT_1, TC.ACCENT_2, TC.ACCENT_3, TC.ACCENT_4


def slides(d, R) -> None:
    s1, b1 = R.vs(PM, S1), R.vs(PM, "b1")
    wave = R.ev(PM, "b0", "wave")
    runs, crit = tr(R.meta["runs"]), tr(R.meta["critical_vehicles"])
    peaks = [("Akşam, aşırı yük", PM), ("Sabah zirvesi", AM)]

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
        "Sokaklar OpenStreetMap'ten. GEH hedefi zirvelerde tutmuyor. Bu yüzden stratejileri birbiriyle karşılaştırıyoruz; İzmir'de şu kadar dakika kazanılır demiyoruz.\nKendi bulduğumuz iki hata: akşam katsayısı 1,14 değil 0,85 olmalıydı, yani buradaki 'akşam %100' sayılan yollarda yaklaşık %134 yük demek. Ayrıca akşam talebinin %25'i üç kavşağın içinde bitiyor. Üçüncü bir zayıflık: trafiği bugünkü planların kapasitesine göre dağıtmıştık. Bu varsayımı kaldırınca B1 ve S1 yine bugünkü planları geçiyor, ama kazanç daha küçük; bunu şimdilik yalnızca üç ayar tohumuyla gördük. Yeni ikiz v3'te ise sıralama bu varsayıma göre tersine dönüyor, bu yüzden v3'ü sıralama için kullanmıyoruz.",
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
            "- Akşam katsayısı 1,14 yerine 0,85 olmalıydı: buradaki “akşam %100” bir aşırı yük senaryosu.",
            "- Akşam talebinin %25'i üç kavşağın içinde bitiyor.",
            "- Trafik, bugünkü planların kapasitesine göre dağıtılmıştı. Bu varsayım olmadan da B1 ve S1 bugünkü planları geçti, ama kazanç daha küçük (3 ayar tohumu).",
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
    order = ["s1_acyclic", "b1", "b2", "s1_cyclic", "s3", "s2_dqn", "s2_ippo"]
    s = d.slide(
        "Kuyruğa bakan basit kural en çok gecikmeyi azalttı",
        f"Toplam gecikmenin bugünkü planlara göre değişimi. Max-pressure akşam {pct(s1['pct'])}, sabah {pct(R.vs(AM, S1)['pct'])}. Yalnızca sabit planları yeniden ayarlamak bile {pct(b1['pct'])} ve {pct(R.vs(AM, 'b1')['pct'])} getiriyor. Öğrenen yöntemler burada kazanmadı; bunu saklamıyoruz.",
        R.source,
    )
    for i, (label, sc) in enumerate(peaks):
        rows = [R.vs(sc, k) for k in order]
        d.bars(
            s,
            0.6 + 6.2 * i,
            1.5,
            5.9,
            5.3,
            [f"{STRATEGY[k]}  {pct(r['pct'])}" for k, r in zip(order, rows, strict=True)],
            [("Gecikme", [r["pct"] for r in rows], [r["pct_ci95"] for r in rows], GREEN)],
            "pct",
            f"{label}: toplam gecikmedeki değişim",
            highlight=0,
            labels=False,
        )

    # 8
    s = d.slide(
        "Aynı trafik, iki yönetim: önce ve sonra",
        "Aynı araçlar, aynı tohum. Solda bugünkü planlar (varsayım), sağda max-pressure. Bu tek bir koşu, yani bir örnek. Kanıt, önceki slayttaki 12 tohum. Yakın planlarda kaybedenler de görünüyor: Basmane'de ve Çankaya'da bazı kollar daha uzun bekliyor.",
        R.source,
    )
    d.video(s, "2_once_sonra.mp4", 0.6, 1.55, 8.6, "Video: önce ve sonra")
    d.stat(
        s, 9.6, 1.7, 3.2, pct(s1["pct"]), f"toplam gecikme, akşam (±{tr(s1['pct_ci95'], 1)} puan)"
    )
    d.stat(s, 9.6, 3.5, 3.2, pct(R.vs(PM, S1, "throughput")["pct"]), "varışını tamamlayan araç")
    d.stat(s, 9.6, 5.1, 3.2, pct(R.vs(PM, S1, "co2")["pct"]), "CO₂ (g/km)")

    # 9
    cats = ["Yan sokaklarda en kötü %5", "Basmane"]
    pil = R.r["detail"][PM]
    vals = {
        k: [R.mean(PM, k, "side_street"), pil[k]["pilots"]["basmane"]["delay_s"]]
        for k in ("b0", "b1", S1)
    }
    s = d.slide(
        "Bedeli var: yan sokaklar ve Basmane daha uzun bekliyor",
        f"Max-pressure ile en kötü yan sokaklarda gecikme {tr(vals['b0'][0])} saniyeden {tr(vals[S1][0])} saniyeye, Basmane'de {tr(vals['b0'][1])} saniyeden {tr(vals[S1][1])} saniyeye çıkıyor. Bunu kabul etmeyen bir şehir B1 ile yetinmeli. Şimdi bekleme süresini de hesaba katan adil bir sürüm üzerinde çalışıyoruz.",
        R.source.replace(" · çubuklar: %95 güven aralığı", ""),
    )
    d.bars(
        s,
        0.6,
        1.5,
        7.9,
        5.3,
        cats,
        [
            ("Bugünkü planlar", vals["b0"], None, GREY),
            ("B1", vals["b1"], None, TC.ACCENT_5),
            ("S1", vals[S1], None, GREEN),
        ],
        title="Araç başına gecikme (saniye), akşam aşırı yükü",
        legend=True,
    )
    d.card(
        s,
        8.9,
        1.7,
        3.8,
        2.3,
        "S1 kime uygun?",
        "Ana akışı önceleyen, algılayıcısı sağlam bir ağa. Algılayıcıların %10'u bozulunca kazanç belirgin değil.",
    )
    d.card(
        s,
        8.9,
        4.3,
        3.8,
        2.3,
        "B1 kime uygun?",
        "Yan sokaklarda ek bekleme istemeyen bir şehre. Yeni donanım gerekmiyor.",
    )

    # 10
    pk = ["b1", "b1|street_package", S1, f"{S1}|street_package"]
    names = ["B1", "B1 + sokak düzenlemesi", "S1", "S1 + sokak düzenlemesi"]
    s = d.slide(
        "İki sokak düzenlemesi kazancı büyütüyor",
        "Otobüs cepleri ve Çankaya'da Gazi Osman Paşa Bulvarı'ndan sola dönüş yasağı. Bütün ceplerin yapılabildiğini varsaydık, yani bu bir üst sınır. Karar belediyenin.",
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

    # 11
    s = d.slide(
        "Yeşil dalga ambulansın yolunu neredeyse yarıya indiriyor",
        f"Bugünkü planlarla akşam {tr(wave['base_s'])} saniyeden {tr(wave['time_s'])} saniyeye. Hedef %50 idi, tutmadı. Bütün ışıklar yeşil ve yol boşken bile kazanç en çok {pct(-abs(wave['ceiling_pct']))} olurdu; mümkün olanın %{tr(wave['share_of_ceiling_pct'])} kadarını alıyoruz.",
        R.source,
    )
    d.video(
        s,
        "3_ambulans_yesil_dalga.mp4",
        0.6,
        1.55,
        8.6,
        "Video: ambulans, yeşil dalga olmadan ve yeşil dalgayla",
    )
    d.stat(s, 9.6, 1.7, 3.2, pct(wave["vs_today"]["pct"]), "yolculuk süresi (hedef −%50)")
    d.stat(
        s,
        9.6,
        3.5,
        3.2,
        f"{tr(wave['base_s'])} → {tr(wave['time_s'])} s",
        "akşam, Konak Pier → Alsancak Garı",
        TC.TEXT_2,
    )
    d.stat(
        s,
        9.6,
        5.1,
        3.2,
        f"%{tr(wave['share_of_ceiling_pct'])}",
        "bu sokaklarda mümkün olan kazancın payı",
        TC.TEXT_2,
    )

    # 12
    s = d.slide(
        "Kameralar trafiği sayıyor, ışıkları yönetmiyor",
        "Talatpaşa'daki kameranın gerçek kayıtlarından sayım. Elle sayımla karşılaştırdık: canlı model araçların %46'sını, çevrimdışı model %71'ini yakalıyor. Bu yüzden kamera sayısını gerçek hacim diye sunmuyoruz. Görüntü depoya girmiyor, yalnızca sayılar.",
        "Kaynak: edge/reports/flows, edge/reports/detection (elle sayım, Tekel Meydanı); kayıtlı oturumlar",
    )
    d.picture(s, FIG / "real_camera.png", 0.6, 1.5, 6.6, 5.3, "Kameradan otomatik sayım")
    d.stat(s, 7.7, 1.6, 5.0, "%71", "çevrimdışı modelin yakaladığı araç payı (elle sayıma göre)")
    d.stat(s, 7.7, 3.3, 5.0, "%46", "canlı modelin yakaladığı araç payı", AMBER)
    d.text(
        s,
        7.7,
        5.1,
        5.0,
        1.6,
        [
            "- Yalnızca hafta içi 09:00–17:00, tek bağlantı",
            "- Depoda görüntü ve yayın adresi yok",
            "- Kamera verisi ışık kararına girmez",
        ],
        size=16,
    )

    # 13
    rows = [["Hedef (proje önerisi)", "Hedeflenen", "Ölçülen (S1, akşam)", "Durum"]]
    for c in R.r["scorecard"]:
        got = (
            c.get("measured_text", "")
            .replace(".", ",")
            .replace("p95 15,7 to 19,8 ms, by runtime", "p95 15,7–19,8 ms (geliştirme bilgisayarı)")
        )
        if "measured_pct" in c:
            got = f"{pct(c['measured_pct'], 1)} (±{tr(c['ci95_pct'], 1)})"
        elif "measured" in c:
            got = f"{tr(c['measured'])} ({runs} koşu)"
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
        "Tutmayan hedefleri de olduğu gibi gösteriyoruz. Kavşaklardaki bekleme arttı, yani tutmadı. Kamera modelinin gecikmesi geliştirme bilgisayarında ölçüldü; Jetson üzerinde henüz ölçülmedi. Arıza güvenliği Tolga'da, kuyruk analizi ve maliyet Ayça'da sürüyor.",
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
             ("Planları yenileyin", f"Zirve için sabit planlar (B1): akşam {pct(b1['pct'])}, sabah {pct(R.vs(AM, 'b1')['pct'])} gecikme. Yeni donanım gerekmez."),
             ("Sokağı düzenleyin", "Otobüs cepleri ve Çankaya'da sola dönüş yasağı için saha kararı."),
             ("Gözetimli deneyin", "S1 önce gölge modunda, sonra bir iki kavşakta; geri dönüş kuralıyla.")]  # fmt: skip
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

    b0, s1 = (R.mean(PM, k, "side_street") for k in ("b0", S1))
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
        "Yedek: Basit yöntem neden yapay zekâyı geçiyor?",
        [
            "Sıkışık ağda en değerli bilgi yerel: hangi kuyruk uzun, öndeki sokakta yer var mı? Max-pressure tam buna bakıyor.",
            f"En iyi öğrenen yöntem ({STRATEGY[best]}) akşam {pct(R.vs(PM, best)['pct'])}, sabah {pct(R.vs(AM, best)['pct'])} getirdi.",
            "Öğrenen yöntem eğitim trafiğine bağlı, açıklaması ve denetimi zor.",
            "Bu, yapay zekâ hiçbir yerde işe yaramaz demek değil; bu ağda ve bu eğitimle kazanmadı.",
        ],
        "delay_vs_b0.png",
        "Soru: Neden yapay zekâ önermiyorsunuz?",
    )
    qa(
        "Yedek: Yan sokaklara ne oluyor?",
        [
            f"Max-pressure ile en kötü yan sokaklarda gecikme {tr(b0)} saniyeden {tr(s1)} saniyeye çıkıyor.",
            f"B1 ile {tr(R.mean(PM, 'b1', 'side_street'))} saniye.",
            "Bir faz 120 saniyeden uzun beklerse sıradaki yeşili alır.",
            "Bekleme süresini de sayan adil sürüm değerlendiriliyor.",
        ],
        "routes.png",
        "Soru: Yan sokaklar ne oluyor?",
    )
    qa(
        "Yedek: Hangi kameralar canlı?",
        [
            "Gösterimde canlı kamera yok: belediye sunucusuna yalnızca hafta içi 09:00–17:00 arasında, tek bağlantıyla bağlanıyoruz.",
            "Panelde Tekel Meydanı'nın kayıtlı oturumu, tarihi ve saatiyle görünür.",
            "Diğer kamera kutuları sentetik ve öyle etiketli.",
        ],
        "tekel_lanes_map.png",
        "Soru: Kameralar canlı mı?",
        "Kaynak: ADR 0007, ADR 0008",
    )
    qa(
        "Yedek: Algılayıcılar bozulursa?",
        [
            "Talep, gürültü, sapma ve bozuk algılayıcı denemeleri yapıldı.",
            "Algılayıcıların %10'u susunca S1'in kazancı belirgin olmaktan çıkıyor.",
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
