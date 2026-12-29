import 'package:material_ui/material_ui.dart';
import 'package:pantrybridge_shared/pantrybridge_shared.dart';
import 'package:url_launcher/url_launcher.dart';

import 'l10n/app_localizations.dart';
import 'ui/supplier_view_model.dart';

void main() {
  runApp(const PantryBridgeSupplierApp());
}

class PantryBridgeSupplierApp extends StatefulWidget {
  const PantryBridgeSupplierApp({super.key});

  @override
  State<PantryBridgeSupplierApp> createState() => _PantryBridgeSupplierAppState();
}

class _PantryBridgeSupplierAppState extends State<PantryBridgeSupplierApp> {
  final SupplierViewModel _vm = SupplierViewModel();

  @override
  void initState() {
    super.initState();
    _vm.bootstrapDemoSupplier(asDriver: true);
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
          title: 'PantryBridge Supplier & Driver',
          theme: PantryTheme.light(),
          locale: _vm.locale,
          localizationsDelegates: const [
            AppLocalizations.delegate,
            ...GlobalMaterialLocalizations.delegates,
          ],
          supportedLocales: const [Locale('en'), Locale('hi')],
          home: SupplierHomeScreen(vm: _vm),
        );
      },
    );
  }
}

class SupplierHomeScreen extends StatefulWidget {
  const SupplierHomeScreen({super.key, required this.vm});
  final SupplierViewModel vm;

  @override
  State<SupplierHomeScreen> createState() => _SupplierHomeScreenState();
}

class _SupplierHomeScreenState extends State<SupplierHomeScreen> {
  final Map<int, TextEditingController> _otpControllers = {};

  Future<void> _navigateToDock(int orderId) async {
    final nav = await widget.vm.fetchNavigation(orderId);
    final uri = Uri.parse(nav.googleMapsDirectionsUrl);
    await launchUrl(uri, mode: LaunchMode.externalApplication);
  }

  @override
  void dispose() {
    for (final c in _otpControllers.values) {
      c.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final vm = widget.vm;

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
      body: vm.loading
          ? const Center(child: CircularProgressIndicator())
          : vm.error != null
              ? Center(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(vm.error!),
                      const SizedBox(height: 8),
                      ElevatedButton(
                        onPressed: () => vm.bootstrapDemoSupplier(asDriver: vm.driverMode),
                        child: const Text('Retry'),
                      ),
                    ],
                  ),
                )
              : Column(
                  children: [
                    Padding(
                      padding: const EdgeInsets.fromLTRB(12, 8, 12, 4),
                      child: SegmentedButton<bool>(
                        segments: [
                          ButtonSegment(value: false, label: Text(l10n.managerMode), icon: const Icon(Icons.store)),
                          ButtonSegment(value: true, label: Text(l10n.driverMode), icon: const Icon(Icons.local_shipping)),
                        ],
                        selected: {vm.driverMode},
                        onSelectionChanged: (sel) => vm.bootstrapDemoSupplier(asDriver: sel.first),
                      ),
                    ),
                    Expanded(
                      child: ListView.builder(
                        padding: const EdgeInsets.all(12),
                        itemCount: vm.orders.length,
                        itemBuilder: (ctx, i) {
                          final o = vm.orders[i];
                          final otpCtrl = _otpControllers.putIfAbsent(o.id, TextEditingController.new);
                          return Card(
                            color: vm.driverMode ? const Color(0xFF10261D) : PantryTheme.surface,
                            margin: const EdgeInsets.only(bottom: 12),
                            child: Padding(
                              padding: const EdgeInsets.all(14),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    o.buyerName,
                                    style: TextStyle(
                                      fontSize: 17,
                                      fontWeight: FontWeight.w800,
                                      color: vm.driverMode ? Colors.white : PantryTheme.ink,
                                    ),
                                  ),
                                  Text(
                                    '${o.poNumber} · ${o.status.replaceAll('_', ' ')} · ${o.slotLabel}',
                                    style: TextStyle(
                                      fontSize: 12,
                                      color: vm.driverMode ? Colors.white70 : PantryTheme.muted,
                                    ),
                                  ),
                                  const SizedBox(height: 6),
                                  Text(
                                    '${l10n.collectCod}: ${formatInr(o.balanceDuePaise)}',
                                    style: TextStyle(
                                      fontWeight: FontWeight.w700,
                                      color: vm.driverMode ? const Color(0xFFF7C87E) : PantryTheme.brand,
                                    ),
                                  ),
                                  const SizedBox(height: 10),
                                  if (o.fulfillmentMode == 'delivery')
                                    FilledButton.icon(
                                      style: FilledButton.styleFrom(backgroundColor: PantryTheme.accent),
                                      onPressed: () => _navigateToDock(o.id),
                                      icon: const Icon(Icons.navigation),
                                      label: Text(l10n.navigateToDock),
                                    ),
                                  if (o.status != 'delivered' && o.status != 'picked_up') ...[
                                    const SizedBox(height: 10),
                                    Row(
                                      children: [
                                        Expanded(
                                          child: TextField(
                                            controller: otpCtrl,
                                            keyboardType: TextInputType.number,
                                            style: TextStyle(color: vm.driverMode ? Colors.white : PantryTheme.ink),
                                            decoration: InputDecoration(
                                              hintText: '6-digit OTP',
                                              hintStyle: TextStyle(color: vm.driverMode ? Colors.white54 : PantryTheme.muted),
                                              isDense: true,
                                              border: const OutlineInputBorder(),
                                            ),
                                          ),
                                        ),
                                        const SizedBox(width: 8),
                                        FilledButton(
                                          onPressed: () => vm.completeHandover(
                                            orderId: o.id,
                                            otp: otpCtrl.text.trim(),
                                            codCollectedPaise: o.balanceDuePaise,
                                          ),
                                          child: Text(l10n.verifyHandover),
                                        ),
                                      ],
                                    ),
                                  ],
                                ],
                              ),
                            ),
                          );
                        },
                      ),
                    ),
                  ],
                ),
    );
  }
}
