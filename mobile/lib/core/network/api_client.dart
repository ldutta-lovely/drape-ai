import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

class ApiException implements Exception {
  final int statusCode;
  final String code;
  final String message;

  const ApiException({
    required this.statusCode,
    required this.code,
    required this.message,
  });

  @override
  String toString() => 'ApiException($statusCode, $code): $message';
}

class DrapeApiClient {
  final String baseUrl;
  final http.Client _http;
  String? _bearerToken;

  DrapeApiClient({
    required this.baseUrl,
    http.Client? httpClient,
  }) : _http = httpClient ?? http.Client();

  String? get bearerToken => _bearerToken;

  void setBearerToken(String? token) {
    _bearerToken = token;
  }

  Map<String, String> _authHeaders({Map<String, String>? extra}) {
    final headers = <String, String>{
      if (_bearerToken != null) 'Authorization': 'Bearer $_bearerToken',
    };
    if (extra != null) {
      headers.addAll(extra);
    }
    return headers;
  }

  Map<String, dynamic> _decodeResponse(http.Response resp) {
    final body = resp.body.isEmpty ? <String, dynamic>{} : jsonDecode(resp.body) as Map<String, dynamic>;
    if (resp.statusCode >= 400) {
      final err = body['error'] as Map<String, dynamic>?;
      throw ApiException(
        statusCode: resp.statusCode,
        code: (err?['code'] as String?) ?? 'HTTP_${resp.statusCode}',
        message: (err?['message'] as String?) ?? resp.body,
      );
    }
    return body;
  }

  Future<Map<String, dynamic>> authProviders() async {
    final resp = await _http.get(
      Uri.parse('$baseUrl/auth/providers'),
    );
    return _decodeResponse(resp);
  }

  Future<Map<String, dynamic>> issueDevToken({
    required String email,
    required String displayName,
  }) async {
    final resp = await _http.post(
      Uri.parse('$baseUrl/auth/dev-token'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'email': email, 'display_name': displayName}),
    );
    final data = _decodeResponse(resp);
    setBearerToken(data['access_token'] as String);
    return data;
  }

  Future<Map<String, dynamic>> createWsTicket(String scanId) async {
    final resp = await _http.post(
      Uri.parse('$baseUrl/auth/ws-ticket'),
      headers: _authHeaders(extra: {'Content-Type': 'application/json'}),
      body: jsonEncode({'scan_id': scanId}),
    );
    return _decodeResponse(resp);
  }

  Future<Map<String, dynamic>> logout() async {
    try {
      final resp = await _http.post(
        Uri.parse('$baseUrl/auth/logout'),
        headers: _authHeaders(),
      );
      return _decodeResponse(resp);
    } finally {
      setBearerToken(null);
    }
  }

  Future<Map<String, dynamic>> submitConsent({
    required bool essentialProcessing,
    required bool mlTrainingOptIn,
    required bool analyticsOptIn,
    String policyVersion = '2026-11-v1',
  }) async {
    final resp = await _http.post(
      Uri.parse('$baseUrl/users/me/consent'),
      headers: _authHeaders(extra: {'Content-Type': 'application/json'}),
      body: jsonEncode({
        'policy_version': policyVersion,
        'essential_processing': essentialProcessing,
        'ml_training_opt_in': mlTrainingOptIn,
        'analytics_opt_in': analyticsOptIn,
      }),
    );
    return _decodeResponse(resp);
  }

  Future<Map<String, dynamic>> uploadScan({
    required Uint8List primaryBytes,
    String primaryFilename = 'garment.jpg',
    Uint8List? macroBytes,
    Uint8List? labelBytes,
    String? occasion,
    String? season,
    String? weather,
    String? notes,
    String? idempotencyKey,
  }) async {
    final req = http.MultipartRequest('POST', Uri.parse('$baseUrl/scans'));
    req.headers.addAll(_authHeaders(
      extra: {
        if (idempotencyKey != null) 'Idempotency-Key': idempotencyKey,
      },
    ));
    req.files.add(http.MultipartFile.fromBytes('primary_image', primaryBytes, filename: primaryFilename));
    if (macroBytes != null) {
      req.files.add(http.MultipartFile.fromBytes('macro_image', macroBytes, filename: 'macro.jpg'));
    }
    if (labelBytes != null) {
      req.files.add(http.MultipartFile.fromBytes('label_image', labelBytes, filename: 'label.jpg'));
    }
    if (occasion != null && occasion.isNotEmpty) req.fields['occasion'] = occasion;
    if (season != null && season.isNotEmpty) req.fields['season'] = season;
    if (weather != null && weather.isNotEmpty) req.fields['weather'] = weather;
    if (notes != null && notes.isNotEmpty) req.fields['notes'] = notes;

    final streamed = await _http.send(req);
    final resp = await http.Response.fromStream(streamed);
    return _decodeResponse(resp);
  }

  Future<Map<String, dynamic>> getScan(String scanId) async {
    final resp = await _http.get(
      Uri.parse('$baseUrl/scans/$scanId'),
      headers: _authHeaders(),
    );
    return _decodeResponse(resp);
  }

  Stream<Map<String, dynamic>> streamScanEvents(String scanId) async* {
    final req = http.Request('GET', Uri.parse('$baseUrl/scans/$scanId/events'));
    req.headers.addAll(_authHeaders(extra: {'Accept': 'text/event-stream'}));
    final streamed = await _http.send(req);
    if (streamed.statusCode >= 400) {
      throw ApiException(
        statusCode: streamed.statusCode,
        code: 'SSE_ERROR',
        message: 'Failed to open SSE stream (${streamed.statusCode})',
      );
    }

    await for (final line in streamed.stream.transform(utf8.decoder).transform(const LineSplitter())) {
      if (line.startsWith('data: ')) {
        final rawJson = line.substring(6).trim();
        if (rawJson.isNotEmpty) {
          yield jsonDecode(rawJson) as Map<String, dynamic>;
        }
      }
    }
  }

  Future<Map<String, dynamic>> submitOutfitFeedback({
    required String outfitId,
    required String action,
    String? notes,
  }) async {
    final resp = await _http.post(
      Uri.parse('$baseUrl/outfits/$outfitId/feedback'),
      headers: _authHeaders(extra: {'Content-Type': 'application/json'}),
      body: jsonEncode({'action': action, if (notes != null) 'notes': notes}),
    );
    return _decodeResponse(resp);
  }

  Future<Map<String, dynamic>> listWardrobeGarments({
    String? culturalCategory,
    String? query,
  }) async {
    final uri = Uri.parse('$baseUrl/wardrobes/garments').replace(
      queryParameters: {
        if (culturalCategory != null && culturalCategory.isNotEmpty) 'cultural_category': culturalCategory,
        if (query != null && query.isNotEmpty) 'q': query,
      },
    );
    final resp = await _http.get(uri, headers: _authHeaders());
    return _decodeResponse(resp);
  }

  Future<Map<String, dynamic>> saveToWardrobe({
    required String garmentId,
    String? notes,
  }) async {
    final resp = await _http.post(
      Uri.parse('$baseUrl/wardrobes/garments'),
      headers: _authHeaders(extra: {'Content-Type': 'application/json'}),
      body: jsonEncode({
        'garment_id': garmentId,
        if (notes != null && notes.isNotEmpty) 'notes': notes,
      }),
    );
    return _decodeResponse(resp);
  }

  Future<void> removeFromWardrobe(String garmentId) async {
    final resp = await _http.delete(
      Uri.parse('$baseUrl/wardrobes/garments/$garmentId'),
      headers: _authHeaders(),
    );
    if (resp.statusCode >= 400) {
      _decodeResponse(resp);
    }
  }

  Future<Map<String, dynamic>> generateOutfitsFromWardrobe({
    String? anchorGarmentId,
    String? occasion,
    String? season,
    int limit = 5,
  }) async {
    final resp = await _http.post(
      Uri.parse('$baseUrl/outfits/from-wardrobe'),
      headers: _authHeaders(extra: {'Content-Type': 'application/json'}),
      body: jsonEncode({
        if (anchorGarmentId != null) 'anchor_garment_id': anchorGarmentId,
        if (occasion != null && occasion.isNotEmpty) 'occasion': occasion,
        if (season != null && season.isNotEmpty) 'season': season,
        'limit': limit,
      }),
    );
    return _decodeResponse(resp);
  }

  Future<Map<String, dynamic>> buildCustomOutfit({
    required List<String> garmentIds,
    String? title,
    String? occasion,
    String? season,
  }) async {
    final resp = await _http.post(
      Uri.parse('$baseUrl/outfits/build'),
      headers: _authHeaders(extra: {'Content-Type': 'application/json'}),
      body: jsonEncode({
        'garment_ids': garmentIds,
        if (title != null && title.isNotEmpty) 'title': title,
        if (occasion != null && occasion.isNotEmpty) 'occasion': occasion,
        if (season != null && season.isNotEmpty) 'season': season,
      }),
    );
    return _decodeResponse(resp);
  }

  Future<Map<String, dynamic>> exportMyData() async {
    final resp = await _http.get(
      Uri.parse('$baseUrl/users/me/export'),
      headers: _authHeaders(),
    );
    return _decodeResponse(resp);
  }

  Future<Map<String, dynamic>> deleteMyAccount() async {
    final resp = await _http.delete(
      Uri.parse('$baseUrl/users/me'),
      headers: _authHeaders(),
    );
    final data = _decodeResponse(resp);
    setBearerToken(null);
    return data;
  }
}
