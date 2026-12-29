// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for Hindi (`hi`).
class AppLocalizationsHi extends AppLocalizations {
  AppLocalizationsHi([String locale = 'hi']) : super(locale);

  @override
  String get appTitle => 'पैंट्रीब्रिज सप्लायर व ड्राइवर';

  @override
  String get managerMode => 'मैनेजर मोड';

  @override
  String get driverMode => 'ड्राइवर मोड';

  @override
  String get navigateToDock => 'किचन डॉक पर नेविगेट करें';

  @override
  String get verifyHandover => 'OTP जांचें और पूरा करें';

  @override
  String get collectCod => 'COD / बकाया लें';
}
