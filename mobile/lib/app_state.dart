import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import 'api_client.dart';
import 'models.dart';

enum Phase { idle, connecting, ready, failed }

typedef IdTokenSource = Future<String> Function({bool force});

const _serverKey = 'server_url';
const _historyCap = 300;
const _logCap = 100;

/// Holds everything the screens show. REST gives the first picture, the WebSocket keeps it live.
/// Like the web dashboard, changes are batched: listeners are told at most once per second.
class AppState extends ChangeNotifier {
  AppState({required this.api, required this.idToken, SharedPreferences? prefs})
      : _prefs = prefs {
    final saved = prefs?.getString(_serverKey);
    if (saved != null && saved.isNotEmpty) api.baseUrl = saved;
    api.onUnauthorized = _refreshSession;
  }

  final ApiClient api;
  final IdTokenSource idToken;
  final SharedPreferences? _prefs;

  Phase phase = Phase.idle;
  String? error;
  bool connected = false; // WebSocket
  Session? get session => api.session;

  Map<String, RegistryLight> lights = {};
  Map<String, IntersectionView> views = {};
  Metrics metrics = const Metrics();
  List<Emergency> emergencies = [];
  Briefing? briefing;
  List<LogEvent> logs = [];
  List<Link> links = [];
  final Map<String, List<HistoryPoint>> history = {}; // "iid|approach"
  final Map<String, Map<String, dynamic>> signals = {}; // iid -> last signal row

  String get serverUrl => api.baseUrl;

  void setServerUrl(String url) {
    api.baseUrl = url.trim();
    _prefs?.setString(_serverKey, api.baseUrl);
    notifyListeners();
  }

  String lightName(String id) => lights[id]?.name ?? prettyId(id);

  /// Intersections for lists: pilots first, then by name.
  List<IntersectionView> get sortedViews {
    final v = views.values.toList();
    v.sort((a, b) {
      final pa = lights[a.id]?.isPilot == true ? 0 : 1;
      final pb = lights[b.id]?.isPilot == true ? 0 : 1;
      return pa != pb ? pa - pb : lightName(a.id).compareTo(lightName(b.id));
    });
    return v;
  }

  // ---- sign-in / lifecycle ---------------------------------------------------------------
  bool _running = false;
  Timer? _poll;
  Timer? _flush;
  bool _dirty = false;
  WebSocketChannel? _channel;
  bool _disposed = false;

  Future<Session?> _refreshSession() async {
    try {
      return await api.firebaseLogin(await idToken(force: true));
    } catch (_) {
      return null;
    }
  }

  /// Exchanges the Firebase token for a backend session, loads the data, opens the socket.
  Future<void> connect() async {
    if (phase == Phase.connecting) return;
    phase = Phase.connecting;
    error = null;
    notifyListeners();
    try {
      // force: the email_verified claim may have changed since the token was issued.
      api.session = await api.firebaseLogin(await idToken(force: true));
      await loadAll();
      phase = Phase.ready;
      _start();
    } on ApiException catch (e) {
      phase = Phase.failed;
      error = e.status == 404
          ? 'This server has no Firebase sign-in. Set FIREBASE_PROJECT_ID on the backend.'
          : e.message;
    } catch (e) {
      phase = Phase.failed;
      error = e.toString();
    }
    notifyListeners();
  }

  void _start() {
    if (_running) return;
    _running = true;
    _poll = Timer.periodic(const Duration(seconds: 10), (_) => _pollOnce());
    unawaited(_socketLoop());
  }

  Future<void> signOut() async {
    _stop();
    try {
      await api.logout();
    } catch (_) {} // best effort: the token expires anyway
    api.session = null;
    phase = Phase.idle;
    views = {};
    emergencies = [];
    briefing = null;
    logs = [];
    history.clear();
    signals.clear();
    notifyListeners();
  }

  void _stop() {
    _running = false;
    _poll?.cancel();
    _flush?.cancel();
    _flush = null;
    _channel?.sink.close();
    _channel = null;
    connected = false;
  }

  // ---- REST ------------------------------------------------------------------------------
  Future<void> loadAll() async {
    // Each call is independent: one failing endpoint should not blank the whole app.
    Future<void> guard(Future<void> Function() f) async {
      try {
        await f();
      } on ApiException catch (e) {
        if (e.status == 401 || e.status == 0) rethrow; // not signed in / no server
        error = e.message;
      }
    }

    await Future.wait([
      guard(() async => lights = {for (final l in await api.registry()) l.id: l}),
      guard(() async => views = {for (final v in await api.intersections()) v.id: v}),
      guard(() async => metrics = await api.metrics()),
      guard(() async => emergencies = await api.emergencies()),
      guard(() async {
        final b = await api.briefings();
        briefing = b.isEmpty ? null : b.first;
      }),
      guard(() async => logs = await api.logs(limit: _logCap)),
      guard(() async => links = await api.links()),
    ]);
    notifyListeners();
  }

  Future<void> _pollOnce() async {
    // Refreshes stale/offline flags and counters that the socket does not push.
    try {
      final list = await api.intersections();
      for (final v in list) {
        final cur = views[v.id];
        if (cur == null) {
          views[v.id] = v;
        } else {
          cur.status = v.status;
        }
      }
      metrics = await api.metrics();
      _scheduleNotify();
    } catch (_) {}
  }

  Future<List<HistoryPoint>> loadHistory(String iid, String approach) async {
    final key = '$iid|$approach';
    final rows = await api.history(iid, approach);
    history[key] = rows;
    notifyListeners();
    return rows;
  }

  // ---- WebSocket ---------------------------------------------------------------------
  Future<void> _socketLoop() async {
    var first = true;
    while (_running && !_disposed) {
      try {
        final ticket = await api.wsTicket();
        final ch = WebSocketChannel.connect(api.wsUri(ticket));
        _channel = ch;
        await ch.ready;
        connected = true;
        _scheduleNotify();
        if (!first) await loadAll(); // catch up on what we missed while disconnected
        first = false;
        await for (final msg in ch.stream) {
          handleMessage(msg is String ? msg : utf8.decode(msg as List<int>));
        }
      } catch (_) {
        // fall through to the retry delay
      }
      connected = false;
      _scheduleNotify();
      if (_running && !_disposed) await Future<void>.delayed(const Duration(seconds: 2));
    }
  }

  /// One WebSocket message: {"type": ..., "data": ...}. Unknown types are ignored.
  @visibleForTesting
  void handleMessage(String raw) {
    final Object? m;
    try {
      m = jsonDecode(raw);
    } catch (_) {
      return;
    }
    if (m is! Map) return;
    final data = m['data'];
    switch (m['type']) {
      case 'snapshot':
        if (data is Map) {
          final parsed = ((data['intersections'] as List?) ?? const []).map(
            (e) => IntersectionView.fromJson(Map<String, dynamic>.from(e as Map)),
          );
          views = {for (final v in parsed) v.id: v};
          for (final s in (data['signals'] as List?) ?? const []) {
            final row = Map<String, dynamic>.from(s as Map);
            signals[row['intersection_id'] as String] = row;
          }
        }
      case 'telemetry':
        if (data is Map) _onTelemetry(ApproachReadingMsg.parse(Map<String, dynamic>.from(data)));
      case 'emergency':
        if (data is Map) _onEmergency(Emergency.fromJson(Map<String, dynamic>.from(data)));
      case 'briefing':
        if (data is Map) briefing = Briefing.fromJson(Map<String, dynamic>.from(data));
      case 'log':
        if (data is Map) {
          logs = [LogEvent.fromJson(Map<String, dynamic>.from(data)), ...logs];
          if (logs.length > _logCap) logs = logs.sublist(0, _logCap);
        }
      case 'signal':
        if (data is Map) {
          final row = Map<String, dynamic>.from(data);
          signals[row['intersection_id'] as String] = {
            ...?signals[row['intersection_id'] as String],
            ...row,
          };
        }
      default:
        return; // camera, command, ai_runtime, ... are not shown in the app
    }
    _scheduleNotify();
  }

  void _onTelemetry(ApproachReadingMsg t) {
    final view = views.putIfAbsent(
      t.iid,
      () => IntersectionView(id: t.iid, status: 'online', approaches: {}),
    );
    view.status = 'online';
    view.approaches[t.reading.approach] = t.reading;
    final list = history.putIfAbsent('${t.iid}|${t.reading.approach}', () => []);
    list.add(HistoryPoint(
      ts: t.reading.ts,
      queueLengthM: t.reading.queueLengthM,
      occupancyPct: t.reading.occupancyPct,
    ));
    if (list.length > _historyCap) list.removeRange(0, list.length - _historyCap);
  }

  void _onEmergency(Emergency e) {
    emergencies = emergencies.where((x) => x.vehicleId != e.vehicleId).toList();
    if (e.active) emergencies.add(e);
  }

  void _scheduleNotify() {
    _dirty = true;
    _flush ??= Timer(const Duration(seconds: 1), () {
      _flush = null;
      if (_dirty && !_disposed) {
        _dirty = false;
        notifyListeners();
      }
    });
  }

  @override
  void dispose() {
    _disposed = true;
    _stop();
    super.dispose();
  }
}

/// A telemetry WebSocket message: the reading plus its intersection id.
class ApproachReadingMsg {
  ApproachReadingMsg(this.iid, this.reading);
  final String iid;
  final ApproachReading reading;

  static ApproachReadingMsg parse(Map<String, dynamic> j) =>
      ApproachReadingMsg(j['intersection_id'] as String, ApproachReading.fromJson(j));
}
