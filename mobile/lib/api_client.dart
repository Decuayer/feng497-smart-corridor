import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import 'config.dart';
import 'models.dart';
import 'twin.dart';

class ApiException implements Exception {
  ApiException(this.status, this.message);

  /// HTTP status, or 0 when the server could not be reached.
  final int status;
  final String message;

  @override
  String toString() => message;
}

/// Called after a 401: returns a fresh session (e.g. by exchanging a new Firebase token).
typedef SessionRefresher = Future<Session?> Function();

/// REST client for the corridor backend (`/api/v1`, see backend/app/main.py).
class ApiClient {
  ApiClient({required this.baseUrl, http.Client? client}) : _http = client ?? http.Client();

  String baseUrl;
  Session? session;
  SessionRefresher? onUnauthorized;
  final http.Client _http;

  Uri _uri(String path, [Map<String, String>? query]) {
    final base = baseUrl.endsWith('/') ? baseUrl.substring(0, baseUrl.length - 1) : baseUrl;
    final u = Uri.parse('$base${AppConfig.apiPrefix}$path');
    return query == null ? u : u.replace(queryParameters: query);
  }

  /// WebSocket address with a one-time ticket (`ws://host:port/api/v1/ws?ticket=...`).
  Uri wsUri(String ticket) {
    final u = Uri.parse(baseUrl);
    return Uri(
      scheme: u.scheme == 'https' ? 'wss' : 'ws',
      host: u.host,
      port: u.hasPort ? u.port : null,
      path: '${AppConfig.apiPrefix}/ws',
      queryParameters: {'ticket': ticket},
    );
  }

  Future<dynamic> _send(
    String method,
    String path, {
    Map<String, String>? query,
    Object? body,
    bool auth = true,
    bool retried = false,
  }) async {
    final problem = serverUrlProblem(baseUrl);
    if (problem != null) throw ApiException(0, problem);
    final req = http.Request(method, _uri(path, query));
    req.headers['Content-Type'] = 'application/json';
    final s = session;
    if (auth && s != null) req.headers['Authorization'] = 'Bearer ${s.token}';
    if (body != null) req.body = jsonEncode(body);

    http.Response res;
    try {
      res = await http.Response.fromStream(
        await _http.send(req).timeout(const Duration(seconds: 15)),
      );
    } on TimeoutException {
      throw ApiException(0, 'The server did not answer. Is the backend running?');
    } catch (_) {
      throw ApiException(0, 'Cannot reach the server at $baseUrl.');
    }

    if (res.statusCode == 401 && auth && !retried && onUnauthorized != null) {
      final fresh = await onUnauthorized!();
      if (fresh != null) {
        session = fresh;
        return _send(method, path, query: query, body: body, auth: auth, retried: true);
      }
    }
    if (res.statusCode >= 400) throw ApiException(res.statusCode, _detail(res));
    if (res.body.isEmpty) return null;
    return jsonDecode(utf8.decode(res.bodyBytes));
  }

  static String _detail(http.Response res) {
    try {
      final d = jsonDecode(utf8.decode(res.bodyBytes));
      if (d is Map && d['detail'] is String) return d['detail'] as String;
      if (d is Map && d['detail'] is List) return 'The server rejected the request (422).';
    } catch (_) {}
    return switch (res.statusCode) {
      401 => 'You are not signed in.',
      403 => 'Your role is not allowed to do this.',
      404 => 'Not found.',
      429 => 'Too many attempts, try again in a minute.',
      503 => 'The server is not ready yet.',
      _ => 'Server error (${res.statusCode}).',
    };
  }

  // ---- auth ---------------------------------------------------------------------------
  /// Exchanges a Firebase ID token for a backend token (POST /auth/firebase).
  Future<Session> firebaseLogin(String idToken) async {
    final j = await _send('POST', '/auth/firebase', body: {'id_token': idToken}, auth: false);
    return Session.fromJson(Map<String, dynamic>.from(j as Map));
  }

  /// Signs in with a backend user (POST /auth/login), for demos without Firebase.
  Future<Session> passwordLogin(String username, String password) async {
    final j = await _send(
      'POST',
      '/auth/login',
      body: {'username': username, 'password': password},
      auth: false,
    );
    return Session.fromJson(Map<String, dynamic>.from(j as Map));
  }

  Future<void> logout() => _send('POST', '/auth/logout');

  Future<String> wsTicket() async {
    final j = await _send('POST', '/auth/ws-ticket');
    return (j as Map)['ticket'] as String;
  }

  // ---- data ---------------------------------------------------------------------------
  Future<List<RegistryLight>> registry() async {
    final j = await _send('GET', '/registry') as Map;
    return (j['intersections'] as List)
        .map((e) => RegistryLight.fromJson(Map<String, dynamic>.from(e as Map)))
        .toList();
  }

  /// Further pilot areas: recorded simulation results, never live.
  Future<List<PilotArea>> areas() async {
    final j = await _send('GET', '/registry') as Map;
    return ((j['areas'] as List?) ?? const [])
        .map((e) => PilotArea.fromJson(Map<String, dynamic>.from(e as Map)))
        .toList();
  }

  Future<List<IntersectionView>> intersections() async {
    final j = await _send('GET', '/intersections') as List;
    return j.map((e) => IntersectionView.fromJson(Map<String, dynamic>.from(e as Map))).toList();
  }

  Future<List<HistoryPoint>> history(String iid, String approach, {int limit = 120}) async {
    final j =
        await _send(
              'GET',
              '/intersections/$iid/history',
              query: {'approach': approach, 'limit': '$limit'},
            )
            as List;
    return j.map((e) => HistoryPoint.fromJson(Map<String, dynamic>.from(e as Map))).toList();
  }

  Future<Metrics> metrics() async =>
      Metrics.fromJson(Map<String, dynamic>.from(await _send('GET', '/metrics') as Map));

  Future<List<Emergency>> emergencies() async {
    final j = await _send('GET', '/emergencies') as List;
    return j.map((e) => Emergency.fromJson(Map<String, dynamic>.from(e as Map))).toList();
  }

  Future<List<Briefing>> briefings({int limit = 1}) async {
    final j = await _send('GET', '/briefings', query: {'limit': '$limit'}) as List;
    return j.map((e) => Briefing.fromJson(Map<String, dynamic>.from(e as Map))).toList();
  }

  Future<List<LogEvent>> logs({int limit = 50}) async {
    final j = await _send('GET', '/logs', query: {'limit': '$limit'}) as List;
    return j.map((e) => LogEvent.fromJson(Map<String, dynamic>.from(e as Map))).toList();
  }

  Future<AiRuntime?> aiRuntime() async => AiRuntime.parse(await _send('GET', '/ai/runtime'));

  Future<SimMetrics?> simMetrics() async {
    final j = await _send('GET', '/ai/metrics');
    final latest = j is Map ? j['latest'] : null;
    if (latest is! Map) return null;
    // `received` is the backend's clock: an old report must not look live.
    final received = (latest['received'] as num?)?.toDouble();
    return SimMetrics.parse(
      latest,
      at: received == null
          ? DateTime.now()
          : DateTime.fromMillisecondsSinceEpoch((received * 1000).round()),
    );
  }

  Future<List<Map<String, dynamic>>> signals() async {
    final j = await _send('GET', '/signals') as List;
    return j.map((e) => Map<String, dynamic>.from(e as Map)).toList();
  }

  Future<List<CameraInfo>> cameras() async {
    final j = await _send('GET', '/cameras') as List;
    return j.map((e) => CameraInfo.fromJson(Map<String, dynamic>.from(e as Map))).toList();
  }

  /// POST /ai/control (operator or admin): a command to the SIMULATION, audited by the backend
  /// (ADR 0009). Returns the command id; the answer comes later in `ai_runtime.last_command`.
  Future<String> control(Map<String, Object> command) async {
    final j = await _send('POST', '/ai/control', body: command) as Map;
    return '${j['command_id']}';
  }

  Future<List<Link>> links() async {
    final j = await _send('GET', '/links') as List;
    return j.map((e) => Link.fromJson(Map<String, dynamic>.from(e as Map))).toList();
  }

  /// POST /route/recommend (operator or admin). `routes` maps a route id to its link ids.
  Future<RouteResult> recommend(Map<String, List<String>> routes, {double? demandVph}) async {
    final j = await _send(
      'POST',
      '/route/recommend',
      body: {
        'routes': [
          for (final e in routes.entries) {'id': e.key, 'link_ids': e.value},
        ],
        if (demandVph != null) 'demand_vph': demandVph,
      },
    );
    return RouteResult.fromJson(Map<String, dynamic>.from(j as Map));
  }
}
