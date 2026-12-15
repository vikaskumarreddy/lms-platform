import 'package:flutter/material.dart';
import 'responsive_breakpoints.dart';

/// Builder signature for responsive widget rendering
typedef ResponsiveWidgetBuilder = Widget Function(
  BuildContext context,
  BoxConstraints constraints,
  DeviceScreenType screenType,
);

/// A widget that switches between different layout compositions depending on screen size.
class ResponsiveLayout extends StatelessWidget {
  final Widget mobile;
  final Widget? smallTablet;
  final Widget? tablet;
  final Widget? desktop;
  final Widget? largeDesktop;

  const ResponsiveLayout({
    super.key,
    required this.mobile,
    this.smallTablet,
    this.tablet,
    this.desktop,
    this.largeDesktop,
  });

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final width = constraints.maxWidth;
        if (width >= ResponsiveBreakpoints.largeDesktopMin && largeDesktop != null) {
          return largeDesktop!;
        }
        if (width >= ResponsiveBreakpoints.desktopMin && desktop != null) {
          return desktop!;
        }
        if (width >= ResponsiveBreakpoints.tabletMin && tablet != null) {
          return tablet!;
        }
        if (width >= 600 && smallTablet != null) {
          return smallTablet!;
        }
        return mobile;
      },
    );
  }
}

/// A LayoutBuilder wrapper that provides the current [DeviceScreenType].
class ResponsiveLayoutBuilder extends StatelessWidget {
  final ResponsiveWidgetBuilder builder;

  const ResponsiveLayoutBuilder({
    super.key,
    required this.builder,
  });

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final width = constraints.maxWidth;
        final DeviceScreenType type;
        if (width < 600) {
          type = DeviceScreenType.smallMobile;
        } else if (width < ResponsiveBreakpoints.tabletMin) {
          type = DeviceScreenType.largeMobile;
        } else if (width < ResponsiveBreakpoints.desktopMin) {
          type = DeviceScreenType.tablet;
        } else if (width < ResponsiveBreakpoints.largeDesktopMin) {
          type = DeviceScreenType.desktop;
        } else {
          type = DeviceScreenType.largeDesktop;
        }
        return builder(context, constraints, type);
      },
    );
  }
}
