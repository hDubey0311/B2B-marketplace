import 'package:material_ui/material_ui.dart';
import 'package:pantrybridge_shared/pantrybridge_shared.dart';

/// ViewModel managing Supplier Manager mode AND Driver Delivery mode inside one mobile app.
class SupplierViewModel extends ChangeNotifier {
  SupplierViewModel({PantryApiClient? api}) : _api = api ?? PantryApiClient();

  final PantryApiClient _api;
  UserProfile? user;
  bool driverMode = false;
  List<OrderModel> orders = const [];
  List<Map<String, dynamic>> offers = const [];
  bool loading = false;
  String? error;
  Locale locale = const Locale('en');

  void toggleLocale() {
    locale = locale.languageCode == 'en' ? const Locale('hi') : const Locale('en');
    notifyListeners();
  }

  void setDriverMode(bool enabled) {
    driverMode = enabled;
    notifyListeners();
  }

  Future<void> bootstrapDemoSupplier({bool asDriver = false}) async {
    loading = true;
    error = null;
    driverMode = asDriver;
    notifyListeners();
    try {
      // Demo Supplier Manager (id=4) or Driver Raju (id=5) from seeded DB
      user = await _api.demoLogin(asDriver ? 5 : 4);
      await refresh();
    } catch (e) {
      error = e.toString();
    } finally {
      loading = false;
      notifyListeners();
    }
  }

  Future<void> refresh() async {
    orders = await _api.fetchOrders();
    if (!driverMode && user?.role != 'driver') {
      final res = await _api.get('/supplier/offers');
      offers = (res['items'] as List<dynamic>? ?? []).cast<Map<String, dynamic>>();
    }
    notifyListeners();
  }

  Future<NavigationModel> fetchNavigation(int orderId) => _api.fetchNavigation(orderId);

  Future<void> completeHandover({
    required int orderId,
    required String otp,
    int shortQty = 0,
    int codCollectedPaise = 0,
  }) async {
    await _api.post('/orders/$orderId/handover', {
      'otp': otp,
      'short_qty': shortQty,
      'cod_collected_paise': codCollectedPaise,
      'pod_note': driverMode ? 'Delivered via Driver App' : 'Picked up at supplier bay',
    });
    await refresh();
  }
}
