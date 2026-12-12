# IZUM camera streams: what we observed on 2026-12-11

Student project "Izmir Smart Corridor" (FENG 497, Izmir University of Economics). We read the public MJPEG streams of the traffic cameras to test vehicle counting. Times are Izmir time.

## Test

20:00 to 20:06, one round over the 72 listed cameras that have a stream address (71 different streams; CUMHURİYET MEYDANI and GÜMRÜK BORSA have the same one). Up to 4 connections at the same time, about 10 seconds per camera. This is one snapshot, not an availability figure.

| Result | Cameras |
|---|---|
| Live picture (42) | 2. KORDON, ALSANCAK GAR, ALTINYOL, AYYILDIZ KAVSAGI, BORNOVA HÜKÜMET KONAĞI, CUMHURİYET MEYDANI, DENİZMEN KAVŞAĞI, EGE ÜNİVERSİTESİ HASTANESİ, EGEKENT, ESREFPASA, GÖZTEPE, GÜMRÜK BORSA, GÜNDOĞDU MEYDANI, GÜZELBAHÇE GİRİŞİ, HOMEROS BULVARI, KAHRAMANLAR KAPISI, KARYA EVLERİ, KARŞIYAKA NALDÖKEN KÖPRÜSÜ, KONAK DİŞ HASTANESİ, KOSTENCE KOPRUSU KAVSAGI, KÜÇÜKYALI, MARINA KAVSAGI, MESLEK FABRİKASI, MÜRSELPAŞA BULVARI, MİTHATPAŞA END. MES.LİS., NARLIDERE ATIK SU ARTIMA TESİSİ, NARLIDERE FOLKART, ORCANER, PEHLIVANOGLU KAVSAGI, SOĞUKKUYU KAVŞAĞI, SİRİNYER TAPU, TAYPARK, TEKEL MEYDANI, TEPECIK KAVSAGI, YENİ GİRNE KAVŞAĞI, YESILDERE CADDESI, YESILLIK CADDESI BUCA AYRIMI, YEŞİLYURT KAVŞAĞI, ZÜBEYDE HANIM KAVŞAĞI, ÇİĞLİ İTFAİYE, ÜÇYOL KAVŞAĞI, İSLAM ENSTİTÜSÜ |
| Server message "Channel is disabled" (2) | GÜZELYALI, ŞAİR EŞREF BULVARI |
| No reply within 8 seconds (18) | BAHÇELERARASI, BALÇOVA KİPA, BASMANE KAVŞAĞI, BAYRAMYERİ, BMC KAVŞAĞI, BORNOVA STADYUM KAVSAGI, EGEMAK KAVSAGI, EKOL HASTANESİ, ESREFPASA HAST. KAVSAGI, FAHRETTİN ALTAY KAVŞAĞI, GİRNE LUNAPARK, HARMANDALI KAVSAGI, KARŞIYAKA ATARTÜRK ANITI, MALTEPE ASKERİ LİSESİ, MIGROS KAVSAGI, MONTRÖ MEYDANI, İKİÇEŞMELİK, İZMİR ARENA |
| Not clear, the server may have been down (10) | by our ids: adnan-kahveci-koprusu, bahcelerarasi-kopru, bostanli-kopru, folkart-kavsagi, hifzisihha-kavsagi, mksb, narlidere-otoban, seyrek-kopru, smyrna-kavsagi, varyant |

## Drops

- With up to 4 connections, all our running streams stopped together about 5 times in these 6 minutes. New connections got no picture for roughly 30 to 45 seconds each time. A first round at 19:50 showed the same.
- With one connection (20:06 to 20:14), there was no drop in 8 minutes.
- At 21:00 we tried again with one connection at a time. TEKEL MEYDANI worked for 10 seconds. After a 5 second pause, ALSANCAK GAR did not answer within 20 seconds, so we stopped. We do not know whether the camera or the server was the reason.
- At 22:02 we kept one connection open to TEKEL MEYDANI. The server closed it after about 3 minutes, and closed our next connection 5 seconds later. We stopped there.
- Our connections may have caused the drops. We have not proved it, and we do not know whether other users were affected. If they were, we apologise.
- On 2026-12-12 from 15:33 we kept one connection to TEKEL MEYDANI open again, in daylight. The server closed it after 2 min 14 s (1408 pictures), and our next connection after 3 min 3 s (2169 pictures). Each time we waited 60 to 90 seconds and the new connection worked at once. On 2026-12-11 the stream was closed after about 3 minutes too. Our reading: the server ends each stream session after 2 to 3 minutes. We would be glad to know the actual limit.
- We received no HTTP 403 or 429 reply.
- The server does not send its intermediate TLS certificate (RapidSSL TLS RSA CA G1), so some programs cannot verify it.

## Limits we now apply

- Day to day: **one connection, to one camera** (TEKEL MEYDANI), kept open, so no repeated connecting.
- Other cameras: at most one picture per camera per 15 minutes, and only when we decide to check them.
- Camera checks: one connection at a time, 10 seconds per camera, 5 seconds pause, at most one round per hour.
- We stop everything after failures on two cameras, or two failures of our one stream, within 5 minutes. When the server ends a stream after it has worked for at least a minute, we treat that as the end of a normal session: we wait 10 to 15 seconds and connect once more, and only if that fails do we count it. After any other failure we wait 60 to 90 seconds.
- Cameras that say "Channel is disabled", or do not answer twice, are left alone for a day.
- Our requests name the project and its repository in the User-Agent header.
- We publish no stream addresses and no pictures.

## Questions

1. May we use the streams for this project, and under which licence? The open data licence covers the camera list; we found nothing about the streams.
2. How many connections, and how often, are acceptable? Is there a limit on how long one stream may stay open?
3. Is there a better way to get pictures, for example still images?
