import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:web_socket_channel/io.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import 'api_client.dart';
import 'config.dart';
import 'models.dart';
import 'twin.dart';

enum Phase { idle, connecting, ready, failed }

typedef IdTokenSource = Future<String> Function({bool force});

const _serverKey = 'server_url';
const _historyCap = 300;
const _logCap = 200;

/// Holds everything the screens show. REST gives the first picture, the WebSocket keeps it live.
/// Like the web dashboard, changes are batched: listeners are told at most once per second.
class AppState extends ChangeNotifier {
  /// [idToken] is the Firebase token source; null = sign-in with a backend user.
  AppState({required this.api, this.idToken, SharedPreferences? prefs}) : _prefs = prefs {
    final saved = prefs?.getString(_serverKey);
    if (saved != null && serverUrlProblem(saved) == null) api.baseUrl = saved;
    api.onUnauthorized = _refreshSession;
  }

  final ApiClient api;
  final IdTokenSource? idToken;
  final SharedPreferences? _prefs;

  Phase phase = Phase.idle;
  String? error;
  bool connected = false; // WebSocket
  DateTime? lastMessage; // when the socket last delivered something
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
  AiRuntime? runtime;
  SimMetrics? sim;
  List<CameraInfo> cameras = [];

  bool get usesFirebase => idToken != null;
  String get serverUrl => api.baseUrl;

  /// Throws [ApiException] for an address this build may not use.
  void setServerUrl(String url) {
    final problem = serverUrlProblem(url);
    if (problem != null) throw ApiException(0, problem);
    api.baseUrl = url.trim();
    _prefs?.setString(_serverKey, api.baseUrl);
    notifyListeners();
  }

  Provenance get provenance =>
      provenanceOf(runtime: runtime, sim: sim, hasData: views.isNotEmpty, now: DateTime.now());

  List<Preclear> get preclears => activePreclears(logs, DateTime.now(), speed: runtime?.speed ?? 1);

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
    final source = idToken;
    if (source != null) {
      try {
        return await api.firebaseLogin(await source(force: true));
      } on ApiException catch (e) {
        if (e.status == 0) return null; // no connection: keep the session and try again later
      } catch (_) {
        return null;
      }
    }
    // The password is not kept, so an expired backend session needs a new sign-in.
    if (phase == Phase.ready) {
      _stop();
      _forget();
      error = 'Your session has ended. Sign in again.';
      phase = source == null ? Phase.idle : Phase.failed;
      notifyListeners();
    }
    return null;
  }

  /// Exchanges the Firebase token for a backend session, loads the data, opens the socket.
  // force: the email_verified claim may have changed since the token was issued.
  Future<void> connect() =>
      _open(() async => api.firebaseLogin(await idToken!(force: true)), Phase.failed);

  /// Signs in with a backend user. After a failure the login form shows [error].
  Future<void> connectWithPassword(String username, String password) =>
      _open(() => api.passwordLogin(username.trim(), password), Phase.idle);

  Future<void> _open(Future<Session> Function() login, Phase onFailure) async {
    if (phase == Phase.connecting) return;
    phase = Phase.connecting;
    error = null;
    notifyListeners();
    try {
      api.session = await login();
      await loadAll();
      phase = Phase.ready;
      _start();
    } on ApiException catch (e) {
      phase = onFailure;
      error = e.status == 404 && idToken != null
          ? 'This server has no Firebase sign-in. Set FIREBASE_PROJECT_ID on the backend.'
          : e.message;
    } catch (e) {
      phase = onFailure;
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
    _forget();
    error = null;
    phase = Phase.idle;
    notifyListeners();
  }

  void _forget() {
    api.session = null;
    views = {};
    emergencies = [];
    briefing = null;
    logs = [];
    history.clear();
    signals.clear();
    runtime = null;
    sim = null;
    cameras = [];
    lastMessage = null;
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
      guard(
        () async => logs = [
          for (final e in await api.logs(limit: 500))
            if (e.severity != 'debug') e,
        ].take(_logCap).toList(),
      ),
      guard(() async => links = await api.links()),
      guard(() async {
        for (final row in await api.signals()) {
          signals['${row['intersection_id']}'] = row;
        }
      }),
      guard(() async => runtime = await api.aiRuntime()),
      guard(() async => sim = await api.simMetrics()),
      guard(() async => cameras = await api.cameras()),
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
      cameras = await api.cameras();
      _scheduleNotify();
    } catch (_) {}
  }

  /// Sends a command to the simulation and waits for the AI's answer (at most [patience]).
  /// Returns `last_command` of the runtime report, or null when it did not answer in time.
  Future<LastCommand?> command(
    Map<String, Object> body, {
    Duration patience = const Duration(seconds: 12),
  }) async {
    final id = await api.control(body);
    final end = DateTime.now().add(patience);
    while (DateTime.now().isBefore(end) && !_disposed) {
      if (runtime?.last?.id == id) return runtime!.last;
      await Future<void>.delayed(const Duration(milliseconds: 200));
    }
    return null;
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
        final ch = IOWebSocketChannel.connect(
          api.wsUri(ticket),
          pingInterval: const Duration(seconds: 5), // notices a dead Wi-Fi link
          connectTimeout: const Duration(seconds: 10),
        );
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
      unawaited(_channel?.sink.close().catchError((_) {}));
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
    lastMessage = DateTime.now();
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
          runtime = AiRuntime.parse(data['ai_runtime']) ?? runtime;
        }
      case 'telemetry':
        if (data is Map) _onTelemetry(ApproachReadingMsg.parse(Map<String, dynamic>.from(data)));
      case 'emergency':
        if (data is Map) _onEmergency(Emergency.fromJson(Map<String, dynamic>.from(data)));
      case 'briefing':
        if (data is Map) briefing = Briefing.fromJson(Map<String, dynamic>.from(data));
      case 'log':
        if (data is Map) {
          final e = LogEvent.fromJson(Map<String, dynamic>.from(data));
          // debug events (every signal command) would push everything else out of the list
          if (e.severity == 'debug' || logs.any((x) => x.id == e.id)) return;
          logs = [e, ...logs];
          if (logs.length > _logCap) logs = logs.sublist(0, _logCap);
        }
      case 'ai_runtime':
        runtime = AiRuntime.parse(data) ?? runtime;
      case 'sim_metrics':
        sim = SimMetrics.parse(data, at: DateTime.now()) ?? sim;
      case 'signal':
        if (data is Map) {
          final row = Map<String, dynamic>.from(data);
          signals[row['intersection_id'] as String] = {
            ...?signals[row['intersection_id'] as String],
            ...row,
          };
        }
      default:
        return; // camera pictures' numbers are polled, commands are not shown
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
    list.add(
      HistoryPoint(
        ts: t.reading.ts,
        queueLengthM: t.reading.queueLengthM,
        occupancyPct: t.reading.occupancyPct,
      ),
    );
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
