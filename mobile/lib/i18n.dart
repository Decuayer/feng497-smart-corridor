import 'package:flutter/widgets.dart';
import 'package:provider/provider.dart';

import 'settings.dart';

/// English is the key; Turkish comes from this table (test/i18n_test.dart checks that every text
/// used in lib/ is here). `{}` is filled with the arguments in order.
const Map<String, String> turkish = {
  // navigation and common
  'Live': 'Canlı',
  'Map': 'Harita',
  'Control': 'Kontrol',
  'Alerts': 'Uyarılar',
  'Routes': 'Rotalar',
  'Settings': 'Ayarlar',
  'Language': 'Dil',
  'Appearance': 'Görünüm',
  'System': 'Sistem',
  'Light': 'Açık',
  'Dark': 'Koyu',
  'Sign out': 'Çıkış yap',
  'Role: {}': 'Rol: {}',
  'viewer': 'izleyici',
  'operator': 'operatör',
  'admin': 'yönetici',
  'Cancel': 'Vazgeç',
  'Save': 'Kaydet',
  'Try again': 'Yeniden dene',
  'Connected': 'Bağlı',
  // pilot areas
  'Pilot areas': 'Pilot alanlar',
  'Pilot area': 'Pilot alan',
  'RECORDED SIMULATION': 'KAYITLI SİMÜLASYON',
  'Not live. The traffic of this area is assumed, no count exists: the numbers show how the strategies behave here, not a benefit for İzmir. The fixed plans were computed for exactly this traffic, which favours them.':
      'Canlı değil. Bu alanda sayım yok, trafik varsayıma dayanıyor: sayılar stratejilerin burada nasıl davrandığını gösterir, İzmir için kazancı değil. Sabit planlar tam bu trafiğe göre hesaplandı, bu onlara avantaj sağlar.',
  'Not live. One street of this area is counted, the other traffic is assumed: the numbers show how the strategies behave here, not a benefit for İzmir. The fixed plans were computed for exactly this traffic, which favours them.':
      'Canlı değil. Bu alanda bir caddenin sayımı var, diğer trafik varsayıma dayanıyor: sayılar stratejilerin burada nasıl davrandığını gösterir, İzmir için kazancı değil. Sabit planlar tam bu trafiğe göre hesaplandı, bu onlara avantaj sağlar.',
  'Total delay, mean of {} simulated days': 'Toplam gecikme, {} simüle günün ortalaması',
  '{} veh-h (±{})': '{} araç-saat (±{})',
  'against the fixed plans: {} % (±{})': 'sabit planlara göre: %{} (±{})',
  'no clear difference from the fixed plans': 'sabit planlardan belirgin farkı yok',
  'slowest side streets: {} s': 'en yavaş yan sokaklar: {} s',
  'No further pilot area.': 'Başka pilot alan yok.',
  'No results for this area yet.': 'Bu alan için henüz sonuç yok.',
  'S1 max-pressure': 'S1 max-pressure',
  'Fixed plans': 'Sabit planlar',
  'S1-fair': 'S1-adil',
  // provenance
  'SIMULATION': 'SİMÜLASYON',
  'SYNTHETIC': 'SENTETİK',
  'LIVE CAMERA': 'CANLI KAMERA',
  'RECORDED': 'KAYIT',
  'Digital twin (SUMO), not street data': 'Dijital ikiz (SUMO), sokak verisi değil',
  'Generated test data, not street data': 'Üretilmiş test verisi, sokak verisi değil',
  'The simulation is not reporting: last known values':
      'Simülasyon veri göndermiyor: son bilinen değerler',
  'Waiting for the first data': 'İlk veri bekleniyor',
  // connection
  'Offline. Reconnecting… Last data {}': 'Çevrimdışı. Yeniden bağlanılıyor… Son veri {}',
  'Offline. Reconnecting…': 'Çevrimdışı. Yeniden bağlanılıyor…',
  'Connecting to the corridor server…': 'Koridor sunucusuna bağlanılıyor…',
  'Could not connect.': 'Bağlanılamadı.',
  'Your session has ended. Sign in again.': 'Oturumunuz sona erdi. Yeniden giriş yapın.',
  'Server: {}': 'Sunucu: {}',
  'Change server': 'Sunucuyu değiştir',
  'Backend URL': 'Sunucu adresi',
  'Server': 'Sunucu',
  'Hide server': 'Sunucuyu gizle',
  // sign-in
  'Izmir Smart Corridor': 'İzmir Akıllı Koridor',
  'Operator app': 'Operatör uygulaması',
  'Email': 'E-posta',
  'User name': 'Kullanıcı adı',
  'Password': 'Parola',
  'Sign in': 'Giriş yap',
  'Create account': 'Hesap oluştur',
  'Forgot password': 'Parolamı unuttum',
  'If the account exists, a reset email is on its way.':
      'Hesap varsa sıfırlama e-postası gönderildi.',
  'Demo sign-in with a backend user (no Firebase).':
      'Sunucu kullanıcısıyla demo girişi (Firebase yok).',
  'Verify your email': 'E-postanızı doğrulayın',
  'We sent a link to {}. Open it, then come back and continue. Only verified accounts that an administrator has allowed can use the corridor data.':
      '{} adresine bir bağlantı gönderdik. Açın, sonra dönüp devam edin. Koridor verisini yalnızca yöneticinin izin verdiği doğrulanmış hesaplar kullanabilir.',
  'I verified, continue': 'Doğruladım, devam et',
  'Send the email again': 'E-postayı yeniden gönder',
  'Email sent again.': 'E-posta yeniden gönderildi.',
  'Not verified yet. Open the link in the email first.':
      'Henüz doğrulanmadı. Önce e-postadaki bağlantıyı açın.',
  'Use another account': 'Başka hesap kullan',
  // live
  'Lights online': 'Çevrimiçi ışık',
  '{} stale, {} offline': '{} gecikmeli, {} çevrimdışı',
  'Vehicles in the network': 'Ağdaki araç',
  'of {} critical': 'kritik değer {}',
  'Waiting to enter': 'Girmeyi bekleyen',
  'queues reach the edge of the map': 'kuyruk harita dışına taşıyor',
  'no backlog': 'birikme yok',
  'Network speed': 'Ağ hızı',
  'stops included': 'duruşlar dahil',
  'Total delay so far': 'Toplam gecikme',
  'vehicle-hours, this run': 'araç-saat, bu çalışma',
  'Lights with spillback': 'Geri taşma olan ışık',
  'of {} lights': '{} ışıktan',
  'Average queue (pilots)': 'Ortalama kuyruk (pilotlar)',
  'sum over approaches': 'yaklaşımların toplamı',
  'Emergency vehicles': 'Acil durum araçları',
  'Strategy': 'Strateji',
  'Scenario': 'Senaryo',
  'Demand {} %': 'Talep %{}',
  'Speed ×{}': 'Hız ×{}',
  'Intersections': 'Kavşaklar',
  'Total queue {} m': 'Toplam kuyruk {} m',
  'Waiting for telemetry…': 'Veri bekleniyor…',
  'Cameras': 'Kameralar',
  '{} cameras, {} online': '{} kamera, {} çevrimiçi',
  '{} vehicles in the picture': 'görüntüde {} araç',
  'no picture analysed yet': 'henüz görüntü işlenmedi',
  'Camera numbers are for observation only. They never control a signal.':
      'Kamera sayıları yalnızca gözlem içindir. Hiçbir sinyali kontrol etmez.',
  // intersection
  'No data yet': 'Henüz veri yok',
  'Queue (m)': 'Kuyruk (m)',
  'Occupancy (%)': 'Doluluk (%)',
  'Queue length in metres, last {} min': 'Kuyruk uzunluğu (metre), son {} dk',
  'Lane occupancy in percent, last {} min': 'Şerit doluluğu (yüzde), son {} dk',
  'Collecting data…': 'Veri toplanıyor…',
  'Approach {}, {}': 'Yaklaşım {}, {}',
  'Queue length: {} m': 'Kuyruk uzunluğu: {} m',
  'Occupancy: {} %': 'Doluluk: %{}',
  'Vehicles: {}': 'Araçlar: {}',
  'none': 'yok',
  'car': 'otomobil',
  'bus': 'otobüs',
  'light_commercial': 'hafif ticari',
  'motorcycle': 'motosiklet',
  'ambulance': 'ambulans',
  'fire_truck': 'itfaiye',
  'fire': 'itfaiye',
  'Signal': 'Sinyal',
  'No signal data for this light yet.': 'Bu ışık için henüz sinyal verisi yok.',
  'Phase {}': 'Faz {}',
  'Decided by: {}': 'Kararı veren: {}',
  'Controller: {}': 'Denetleyici: {}',
  'Interlock tripped': 'Kilitleme devrede',
  'green': 'yeşil',
  'yellow': 'sarı',
  'all_red': 'tümü kırmızı',
  'remote': 'uzaktan',
  'local_webster': 'yerel Webster (yedek)',
  'flashing_yellow': 'yanıp sönen sarı',
  'lockout': 'kilitli',
  'preemption': 'acil durum yeşili',
  'online': 'çevrimiçi',
  'stale': 'gecikmeli',
  'offline': 'çevrimdışı',
  'offline at the source': 'kaynakta kapalı',
  'NO DATA': 'VERİ YOK',
  'Delay {} s per vehicle, level {}': 'Araç başına gecikme {} sn, seviye {}',
  // control
  'These controls change the simulation, never a real traffic light.':
      'Bu kontroller simülasyonu değiştirir, gerçek bir trafik ışığını asla.',
  'Your role may only watch. An operator or admin can send commands.':
      'Rolünüz yalnızca izleyebilir. Komutları operatör veya yönetici gönderebilir.',
  'The simulation is not running.': 'Simülasyon çalışmıyor.',
  'Send ambulance': 'Ambulans gönder',
  'Send a simulated ambulance?': 'Simülasyona ambulans gönderilsin mi?',
  'It drives {} and asks the lights for a green wave.':
      '{} güzergâhını kullanır ve ışıklardan yeşil dalga ister.',
  'Route': 'Güzergâh',
  'Corridor of the study (3 km)': 'Çalışmanın koridoru (3 km)',
  'Konak → Alsancak': 'Konak → Alsancak',
  'Alsancak → Konak': 'Alsancak → Konak',
  'Switch strategy?': 'Strateji değiştirilsin mi?',
  '{} will control all lights of the simulation. Each light changes at its next phase end.':
      '{} simülasyondaki tüm ışıkları yönetecek. Her ışık bir sonraki faz sonunda geçer.',
  'Switch': 'Değiştir',
  'Send': 'Gönder',
  'active': 'etkin',
  'changing…': 'değişiyor…',
  'Sent, waiting for the simulation…': 'Gönderildi, simülasyon bekleniyor…',
  'Applied by the simulation.': 'Simülasyon uyguladı.',
  'Accepted: it takes effect at the next phase end.': 'Kabul edildi: sonraki faz sonunda geçerli.',
  'Refused: {}': 'Reddedildi: {}',
  'Green wave': 'Yeşil dalga',
  'No light is being pre-cleared.': 'Şu anda açılan ışık yok.',
  'arriving in {} s': '{} sn sonra varıyor',
  'arriving now': 'şimdi varıyor',
  'Today’s fixed plans': 'Bugünkü sabit planlar',
  'Re-timed fixed plans': 'Yeniden ayarlanmış sabit planlar',
  'Actuated': 'Trafik uyarmalı',
  'Webster': 'Webster',
  'Max-pressure': 'Maksimum basınç',
  'Learned: DQN': 'Öğrenen: DQN',
  'Learned: IPPO': 'Öğrenen: IPPO',
  'Learned: MARL v2': 'Öğrenen: MARL v2',
  'Emergency green wave': 'Acil durum yeşil dalgası',
  'Operator': 'Operatör',
  'Evening overload': 'Akşam aşırı yükü',
  'Morning peak': 'Sabah zirvesi',
  'Evening overload +10 %': 'Akşam aşırı yükü +%10',
  'Evening overload +20 %': 'Akşam aşırı yükü +%20',
  'Evening overload with an incident': 'Kazalı akşam aşırı yükü',
  'Evening overload with emergency vehicles': 'Acil durum araçlı akşam aşırı yükü',
  'Event on the Kordon': 'Kordon’da etkinlik',
  'Off-peak': 'Zirve dışı',
  'Demand from the Tekel camera': 'Tekel kamerasından talep',
  'Recorded camera session': 'Kayıtlı kamera oturumu',
  // alerts
  'No active emergency vehicle.': 'Etkin acil durum aracı yok.',
  'No route announced.': 'Güzergâh bildirilmedi.',
  'Next: {}': 'Sıradaki: {}',
  'Updated {}': 'Güncelleme {}',
  'Operator briefing': 'Operatör özeti',
  'No briefing yet. The AI writes one from the system log every minute.':
      'Henüz özet yok. Yapay zekâ her dakika sistem günlüğünden bir özet yazar.',
  'written from a template': 'şablondan yazıldı',
  'written by {}': '{} yazdı',
  'Recent events': 'Son olaylar',
  'Warnings only': 'Yalnızca uyarılar',
  'All': 'Tümü',
  'Traffic': 'Trafik',
  'Emergency': 'Acil durum',
  'Sensors': 'Sensörler',
  'Commands': 'Komutlar',
  'Nothing to show.': 'Gösterilecek bir şey yok.',
  '{} times, {} to {}': '{} kez, {} ile {} arası',
  '{} synthetic camera messages hidden': '{} sentetik kamera mesajı gizlendi',
  'Presentation mode': 'Sunum modu',
  'Hides the outages of synthetic cameras.': 'Sentetik kameraların kesintilerini gizler.',
  // routes
  'EXAMPLE NETWORK': 'ÖRNEK AĞ',
  'Four example roads with assumed volumes. Not measured, not the digital twin.':
      'Varsayılan trafik hacimli dört örnek yol. Ölçüm değil, dijital ikiz değil.',
  'Roads': 'Yollar',
  'Travel time grows with the volume (BPR formula).':
      'Yolculuk süresi trafik hacmiyle artar (BPR formülü).',
  '{} of {} vehicles/h ({} % full)': '{} / {} araç/sa (%{} dolu)',
  'No links.': 'Yol yok.',
  'Compare two routes': 'İki rotayı karşılaştır',
  'Route A': 'Rota A',
  'Route B': 'Rota B',
  'Demand: {} vehicles/h': 'Talep: {} araç/sa',
  'Recommend a split': 'Dağılım öner',
  'Your role is viewer. The operator role is needed to run this.':
      'Rolünüz izleyici. Bunun için operatör rolü gerekir.',
  'Result': 'Sonuç',
  'fullest road {} %': 'en dolu yol %{}',
  'Balanced split of {} vehicles/h': '{} araç/sa için dengeli dağılım',
  'Alsancak – Konak, main road': 'Alsancak – Konak, ana yol',
  'Alsancak – alternative road': 'Alsancak – alternatif yol',
  'Alternative road – Konak': 'Alternatif yol – Konak',
  'Çankaya connection': 'Çankaya bağlantısı',
  // setup
  'Setup needed': 'Kurulum gerekli',
};

String translate(String text, bool turkishOn, [List<Object?> args = const []]) {
  var out = turkishOn ? (turkish[text] ?? text) : text;
  for (final a in args) {
    out = out.replaceFirst('{}', '$a');
  }
  return out;
}

extension Translate on BuildContext {
  /// The text in the chosen language; rebuilds the widget when the language changes.
  String t(String text, [List<Object?> args = const []]) =>
      translate(text, watch<Settings>().turkish, args);

  /// The same for callbacks (no rebuild).
  String tr(String text, [List<Object?> args = const []]) =>
      translate(text, read<Settings>().turkish, args);
}
