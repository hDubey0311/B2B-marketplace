// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for English (`en`).
class AppLocalizationsEn extends AppLocalizations {
  AppLocalizationsEn([String locale = 'en']) : super(locale);

  @override
  String get appTitle => 'PantryBridge Buyer';

  @override
  String get shopTab => 'Shop';

  @override
  String get ordersTab => 'Orders';

  @override
  String get creditTab => 'Credit';

  @override
  String get compareSellers => 'Compare sellers';

  @override
  String get navigateToPickup => 'Navigate to Supplier Pickup';

  @override
  String get signInPhone => 'Sign in with Phone OTP';

  @override
  String get pickupOtpLabel => 'Pickup / Delivery OTP';
}
