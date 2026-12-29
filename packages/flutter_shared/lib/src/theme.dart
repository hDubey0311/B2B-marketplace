import 'package:material_ui/material_ui.dart';

/// Shared cardamom-and-linen visual theme for both PantryBridge India mobile apps.
class PantryTheme {
  static const Color canvas = Color(0xFFF6F3EC);
  static const Color surface = Color(0xFFFFFFFF);
  static const Color brand = Color(0xFF134E39);
  static const Color accent = Color(0xFFC86D14);
  static const Color ink = Color(0xFF18221D);
  static const Color muted = Color(0xFF5B6760);
  static const Color line = Color(0xFFE2DCD0);

  static ThemeData light() {
    final scheme = ColorScheme.fromSeed(
      seedColor: brand,
      primary: brand,
      secondary: accent,
      surface: surface,
    );
    return ThemeData(
      useMaterial3: true,
      colorScheme: scheme,
      scaffoldBackgroundColor: canvas,
      appBarTheme: const AppBarTheme(
        backgroundColor: surface,
        foregroundColor: ink,
        elevation: 0,
        centerTitle: false,
      ),
      cardTheme: CardThemeData(
        color: surface,
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(14),
          side: const BorderSide(color: line),
        ),
      ),
    );
  }
}

/// Formats Indian Rupee amounts stored in paise (`100` paise = ₹1).
String formatInr(int paise) {
  final rupees = paise / 100.0;
  if (paise % 100 == 0) {
    return '₹${rupees.toStringAsFixed(0)}';
  }
  return '₹${rupees.toStringAsFixed(2)}';
}
