import 'package:material_ui/material_ui.dart';
import 'package:pantrybridge_shared/pantrybridge_shared.dart';

/// ViewModel managing Buyer mobile session, hybrid catalog, Buy Box offers, orders, and Google Maps pickup navigation.
class BuyerViewModel extends ChangeNotifier {
  BuyerViewModel({PantryApiClient? api}) : _api = api ?? PantryApiClient();

  final PantryApiClient _api;
  UserProfile? user;
  List<CatalogItemModel> catalog = const [];
  List<OrderModel> orders = const [];
  Map<String, dynamic>? ledger;
  bool loading = false;
  String? error;
  Locale locale = const Locale('en');

  void toggleLocale() {
    locale = locale.languageCode == 'en' ? const Locale('hi') : const Locale('en');
    notifyListeners();
  }

  Future<void> bootstrapDemoBuyer() async {
    loading = true;
    error = null;
    notifyListeners();
    try {
      user = await _api.demoLogin(1);
      await refreshAll();
    } catch (e) {
      error = e.toString();
    } finally {
      loading = false;
      notifyListeners();
    }
  }

  Future<void> refreshAll() async {
    final results = await Future.wait([
      _api.fetchCatalog(),
      _api.fetchOrders(),
      _api.get('/payments/ledger'),
    ]);
    catalog = results[0] as List<CatalogItemModel>;
    orders = results[1] as List<OrderModel>;
    ledger = results[2] as Map<String, dynamic>;
    notifyListeners();
  }

  Future<void> addOfferToCart(int offerId, int qty, String mode) async {
    await _api.post('/cart/items', {
      'offer_id': offerId,
      'qty': qty,
      'fulfillment_mode': mode,
    });
  }

  Future<List<OfferModel>> fetchOffersForMaster(int masterId) {
    return _api.fetchMasterOffers(masterId);
  }

  Future<NavigationModel> fetchNavigation(int orderId) {
    return _api.fetchNavigation(orderId);
  }
}
