import 'package:material_ui/material_ui.dart';
import 'package:pantrybridge_shared/pantrybridge_shared.dart';
import 'package:url_launcher/url_launcher.dart';

import 'l10n/app_localizations.dart';
import 'ui/buyer_view_model.dart';

void main() {
  runApp(const PantryBridgeBuyerApp());
}

class PantryBridgeBuyerApp extends StatefulWidget {
  const PantryBridgeBuyerApp({super.key});

  @override
  State<PantryBridgeBuyerApp> createState() => _PantryBridgeBuyerAppState();
}

class _PantryBridgeBuyerAppState extends State<PantryBridgeBuyerApp> {
  final BuyerViewModel _vm = BuyerViewModel();

  @override
  void initState() {
    super.initState();
    _vm.bootstrapDemoBuyer();
  }

  @override
  void dispose() {
    _vm.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: _vm,
      builder: (context, _) {
        return MaterialApp(
          title: 'PantryBridge Buyer',
          theme: PantryTheme.light(),
          locale: _vm.locale,
          localizationsDelegates: const [
            AppLocalizations.delegate,
            ...GlobalMaterialLocalizations.delegates,
          ],
          supportedLocales: const [Locale('en'), Locale('hi')],
          home: BuyerHomeScreen(vm: _vm),
        );
      },
    );
  }
}

class BuyerHomeScreen extends StatefulWidget {
  const BuyerHomeScreen({super.key, required this.vm});
  final BuyerViewModel vm;

  @override
  State<BuyerHomeScreen> createState() => _BuyerHomeScreenState();
}

class _BuyerHomeScreenState extends State<BuyerHomeScreen> {
  int _tabIndex = 0;

  Future<void> _openPickupMaps(int orderId) async {
    final nav = await widget.vm.fetchNavigation(orderId);
    final uri = Uri.parse(nav.googleMapsDirectionsUrl);
    await launchUrl(uri, mode: LaunchMode.externalApplication);
  }

  void _showCompareSheet(CatalogItemModel item) async {
    final masterId = item.masterProductId;
    if (masterId == null) return;
    final offers = await widget.vm.fetchOffersForMaster(masterId);
    if (!mounted) return;
    showModalBottomSheet<void>(
      context: context,
      builder: (ctx) => ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Text(
            widget.vm.locale.languageCode == 'hi' ? item.titleHi : item.titleEn,
            style: Theme.of(ctx).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w800),
          ),
          const SizedBox(height: 12),
          for (final o in offers)
            Card(
              child: ListTile(
                title: Text('${o.supplierName} ${o.isFirstParty ? "(1P Assured)" : ""}'),
                subtitle: Text('MOQ ${o.moq} · Stock ${o.stockQty} · ${o.pickupAvailable ? "Pickup & Delivery" : "Delivery"}'),
                trailing: Text(
                  formatInr(o.pricePaise),
                  style: const TextStyle(fontWeight: FontWeight.w800, color: PantryTheme.brand),
                ),
                onTap: () async {
                  await widget.vm.addOfferToCart(o.id, o.moq, 'delivery');
                  if (ctx.mounted) Navigator.pop(ctx);
                },
              ),
            ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final vm = widget.vm;

    Widget body;
    if (vm.loading) {
      body = const Center(child: CircularProgressIndicator());
    } else if (vm.error != null) {
      body = Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(vm.error!, textAlign: TextAlign.center),
              const SizedBox(height: 12),
              ElevatedButton(onPressed: vm.bootstrapDemoBuyer, child: const Text('Retry')),
            ],
          ),
        ),
      );
    } else if (_tabIndex == 0) {
      body = ListView.builder(
        padding: const EdgeInsets.all(12),
        itemCount: vm.catalog.length,
        itemBuilder: (context, i) {
          final item = vm.catalog[i];
          final title = vm.locale.languageCode == 'hi' ? item.titleHi : item.titleEn;
          return Card(
            margin: const EdgeInsets.only(bottom: 10),
            child: ListTile(
              leading: Text(item.emoji, style: const TextStyle(fontSize: 28)),
              title: Text(title, style: const TextStyle(fontWeight: FontWeight.w700)),
              subtitle: Text('${item.packSize} · HSN ${item.hsnCode} · GST ${item.gstRateBps ~/ 100}%\n${item.buyBoxOffer.supplierName}'),
              isThreeLine: true,
              trailing: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text(formatInr(item.buyBoxOffer.pricePaise), style: const TextStyle(fontWeight: FontWeight.w800, color: PantryTheme.brand)),
                  if (item.sellerCount > 1)
                    Text('${item.sellerCount} sellers', style: const TextStyle(fontSize: 11, color: PantryTheme.accent)),
                ],
              ),
              onTap: () => _showCompareSheet(item),
            ),
          );
        },
      );
    } else if (_tabIndex == 1) {
      body = ListView.builder(
        padding: const EdgeInsets.all(12),
        itemCount: vm.orders.length,
        itemBuilder: (context, i) {
          final o = vm.orders[i];
          return Card(
            margin: const EdgeInsets.only(bottom: 10),
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('${o.poNumber} · ${o.fulfillmentMode.toUpperCase()}', style: const TextStyle(fontWeight: FontWeight.w800)),
                  Text('${o.supplierName} · ${o.status.replaceAll('_', ' ')}'),
                  const SizedBox(height: 6),
                  Text('${l10n.pickupOtpLabel}: ${o.handoverOtp}', style: const TextStyle(fontWeight: FontWeight.w700, color: PantryTheme.brand)),
                  const SizedBox(height: 8),
                  if (o.fulfillmentMode == 'pickup')
                    FilledButton.icon(
                      onPressed: () => _openPickupMaps(o.id),
                      icon: const Icon(Icons.navigation),
                      label: Text(l10n.navigateToPickup),
                    ),
                ],
              ),
            ),
          );
        },
      );
    } else {
      final acc = vm.ledger?['buyer_account'] as Map<String, dynamic>?;
      body = Padding(
        padding: const EdgeInsets.all(16),
        child: Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(l10n.creditTab, style: Theme.of(context).textTheme.titleLarge),
                const SizedBox(height: 10),
                Text('Wallet: ${formatInr((acc?['wallet_balance_paise'] as num?)?.toInt() ?? 0)}'),
                Text('Available Credit: ${formatInr((acc?['available_credit_paise'] as num?)?.toInt() ?? 0)}'),
                Text('Terms: Net-${acc?['credit_days'] ?? 0}'),
              ],
            ),
          ),
        ),
      );
    }

    return Scaffold(
      appBar: AppBar(
        title: Text(l10n.appTitle),
        actions: [
          TextButton(
            onPressed: vm.toggleLocale,
            child: Text(vm.locale.languageCode == 'en' ? 'हिन्दी' : 'EN'),
          ),
        ],
      ),
      body: body,
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tabIndex,
        onDestinationSelected: (idx) => setState(() => _tabIndex = idx),
        destinations: [
          NavigationDestination(icon: const Icon(Icons.storefront), label: l10n.shopTab),
          NavigationDestination(icon: const Icon(Icons.local_shipping), label: l10n.ordersTab),
          NavigationDestination(icon: const Icon(Icons.account_balance_wallet), label: l10n.creditTab),
        ],
      ),
    );
  }
}
