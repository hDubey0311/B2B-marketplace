import 'dart:convert';
import 'package:http/http.dart' as http;
import 'models.dart';

/// Stateless HTTP service wrapping the unified PantryBridge India FastAPI backend.
class PantryApiClient {
  PantryApiClient({
    String? baseUrl,
    http.Client? client,
  })  : baseUrl = baseUrl ??
            const String.fromEnvironment(
              'API_BASE_URL',
              defaultValue: 'https://pantrybridge-india-901218528345.asia-south1.run.app/api',
            ),
        _client = client ?? http.Client();

  final String baseUrl;
  final http.Client _client;
  String? authToken;

  Map<String, String> _headers() => {
        'Accept': 'application/json',
        'Content-Type': 'application/json',
        if (authToken != null && authToken!.isNotEmpty) 'Authorization': 'Bearer $authToken',
      };

  Future<Map<String, dynamic>> get(String path) async {
    final res = await _client.get(Uri.parse('$baseUrl$path'), headers: _headers());
    return _decode(res);
  }

  Future<Map<String, dynamic>> post(String path, [Map<String, dynamic>? body]) async {
    final res = await _client.post(
      Uri.parse('$baseUrl$path'),
      headers: _headers(),
      body: jsonEncode(body ?? <String, dynamic>{}),
    );
    return _decode(res);
  }

  Future<Map<String, dynamic>> patch(String path, [Map<String, dynamic>? body]) async {
    final res = await _client.patch(
      Uri.parse('$baseUrl$path'),
      headers: _headers(),
      body: jsonEncode(body ?? <String, dynamic>{}),
    );
    return _decode(res);
  }

  Map<String, dynamic> _decode(http.Response res) {
    final decoded = res.body.isNotEmpty ? jsonDecode(res.body) as Map<String, dynamic> : <String, dynamic>{};
    if (res.statusCode >= 400) {
      throw Exception(decoded['detail'] ?? 'Request failed (${res.statusCode})');
    }
    return decoded;
  }

  Future<UserProfile> demoLogin(int userId) async {
    final data = await post('/auth/demo-login', {'user_id': userId});
    authToken = data['token'] as String?;
    return UserProfile.fromJson(data['user'] as Map<String, dynamic>);
  }

  Future<String?> requestOtp(String phone) async {
    final data = await post('/auth/otp/request', {'phone': phone});
    return data['sandbox_otp'] as String?;
  }

  Future<UserProfile> verifyOtp(String phone, String otp, {String role = 'buyer'}) async {
    final data = await post('/auth/otp/verify', {'phone': phone, 'otp': otp, 'role': role});
    authToken = data['token'] as String?;
    return UserProfile.fromJson(data['user'] as Map<String, dynamic>);
  }

  Future<List<CatalogItemModel>> fetchCatalog({String query = '', bool pickupOnly = false}) async {
    final params = <String, String>{
      if (query.isNotEmpty) 'q': query,
      if (pickupOnly) 'pickup_only': 'true',
    };
    final qs = params.isEmpty ? '' : '?${Uri(queryParameters: params).query}';
    final data = await get('/catalog$qs');
    final items = (data['items'] as List<dynamic>? ?? []);
    return items.map((e) => CatalogItemModel.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<List<OfferModel>> fetchMasterOffers(int masterProductId) async {
    final data = await get('/catalog/master/$masterProductId');
    final offers = (data['all_offers'] as List<dynamic>? ?? []);
    return offers.map((e) => OfferModel.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<List<OrderModel>> fetchOrders() async {
    final data = await get('/orders');
    final items = (data['items'] as List<dynamic>? ?? []);
    return items.map((e) => OrderModel.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<NavigationModel> fetchNavigation(int orderId) async {
    final data = await get('/orders/$orderId/navigation');
    return NavigationModel.fromJson(data);
  }
}
