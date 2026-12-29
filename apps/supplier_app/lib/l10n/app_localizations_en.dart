// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for English (`en`).
class AppLocalizationsEn extends AppLocalizations {
  AppLocalizationsEn([String locale = 'en']) : super(locale);

  @override
  String get appTitle => 'PantryBridge Supplier & Driver';

  @override
  String get managerMode => 'Manager Mode';

  @override
  String get driverMode => 'Driver Mode';

  @override
  String get navigateToDock => 'Navigate to Kitchen Dock';

  @override
  String get verifyHandover => 'Verify OTP & Complete';

  @override
  String get collectCod => 'Collect COD / Balance';
}
