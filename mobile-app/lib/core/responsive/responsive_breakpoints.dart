import 'package:flutter/material.dart';

/// Screen size breakpoints according to design specification:
/// - Small mobile: Below 600px
/// - Large mobile / small tablet: 600–839px
/// - Tablet: 840–1199px
/// - Laptop / desktop: 1200–1599px
/// - Large desktop / ultrawide: 1600px and above
class ResponsiveBreakpoints {
  static const double smallMobileMax = 599.0;
  static const double largeMobileMax = 839.0;
  static const double tabletMax = 1199.0;
  static const double desktopMax = 1599.0;

  static const double tabletMin = 840.0;
  static const double desktopMin = 1200.0;
  static const double largeDesktopMin = 1600.0;

  static const double maxContentWidth = 1440.0;
  static const double maxUltrawideWidth = 1680.0;
  static const double maxAuthCardWidth = 460.0;
  static const double maxDialogWidth = 560.0;
}

/// Device classification based on viewport width
enum DeviceScreenType {
  smallMobile,
  largeMobile,
  tablet,
  desktop,
  largeDesktop,
}

/// Context extensions for responsive layout decisions
extension ResponsiveContext on BuildContext {
  double get screenWidth => MediaQuery.of(this).size.width;
  double get screenHeight => MediaQuery.of(this).size.height;
  Size get screenSize => MediaQuery.of(this).size;
  Orientation get orientation => MediaQuery.of(this).orientation;

  DeviceScreenType get screenType {
    final width = screenWidth;
    if (width < 600) return DeviceScreenType.smallMobile;
    if (width < 840) return DeviceScreenType.largeMobile;
    if (width < 1200) return DeviceScreenType.tablet;
    if (width < 1600) return DeviceScreenType.desktop;
    return DeviceScreenType.largeDesktop;
  }

  /// Mobile layout (< 840px)
  bool get isMobile => screenWidth < ResponsiveBreakpoints.tabletMin;

  /// Strict small phone (< 600px)
  bool get isSmallMobile => screenWidth <= ResponsiveBreakpoints.smallMobileMax;

  /// Large mobile or small tablet (600 - 839px)
  bool get isLargeMobile =>
      screenWidth >= 600 && screenWidth < ResponsiveBreakpoints.tabletMin;

  /// Tablet layout (840 - 1199px)
  bool get isTablet =>
      screenWidth >= ResponsiveBreakpoints.tabletMin &&
      screenWidth <= ResponsiveBreakpoints.tabletMax;

  /// Desktop layout (1200px+)
  bool get isDesktop => screenWidth >= ResponsiveBreakpoints.desktopMin;

  /// Large desktop / ultrawide layout (1600px+)
  bool get isLargeDesktop =>
      screenWidth >= ResponsiveBreakpoints.largeDesktopMin;

  /// Tablet or Desktop (>= 840px)
  bool get isTabletOrDesktop => screenWidth >= ResponsiveBreakpoints.tabletMin;

  /// Pick a value based on the current screen size
  T responsiveValue<T>({
    required T mobile,
    T? smallTablet,
    T? tablet,
    T? desktop,
    T? largeDesktop,
  }) {
    final type = screenType;
    switch (type) {
      case DeviceScreenType.smallMobile:
        return mobile;
      case DeviceScreenType.largeMobile:
        return smallTablet ?? mobile;
      case DeviceScreenType.tablet:
        return tablet ?? smallTablet ?? mobile;
      case DeviceScreenType.desktop:
        return desktop ?? tablet ?? mobile;
      case DeviceScreenType.largeDesktop:
        return largeDesktop ?? desktop ?? tablet ?? mobile;
    }
  }

  /// Standard responsive page horizontal padding
  EdgeInsets get responsivePagePadding {
    if (isSmallMobile) {
      return const EdgeInsets.symmetric(horizontal: 16, vertical: 14);
    } else if (isLargeMobile) {
      return const EdgeInsets.symmetric(horizontal: 20, vertical: 16);
    } else if (isTablet) {
      return const EdgeInsets.symmetric(horizontal: 24, vertical: 20);
    } else {
      return const EdgeInsets.symmetric(horizontal: 32, vertical: 24);
    }
  }

  /// Standard grid spacing
  double get responsiveGutter {
    if (isSmallMobile) return 12.0;
    if (isLargeMobile) return 16.0;
    if (isTablet) return 20.0;
    return 24.0;
  }
}
