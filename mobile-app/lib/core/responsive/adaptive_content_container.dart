import 'package:flutter/material.dart';
import 'responsive_breakpoints.dart';

/// A container that constrains the maximum width of content on larger displays
/// (laptops, desktops, ultrawide monitors) and centers it, preventing stretched UI.
class AdaptiveContentContainer extends StatelessWidget {
  final Widget child;
  final double maxWidth;
  final EdgeInsetsGeometry? padding;
  final AlignmentGeometry alignment;

  const AdaptiveContentContainer({
    super.key,
    required this.child,
    this.maxWidth = ResponsiveBreakpoints.maxContentWidth,
    this.padding,
    this.alignment = Alignment.topCenter,
  });

  @override
  Widget build(BuildContext context) {
    final effectivePadding = padding ??
        (context.isMobile
            ? EdgeInsets.zero
            : EdgeInsets.symmetric(
                horizontal: context.responsiveValue(
                  mobile: 12.0,
                  tablet: 20.0,
                  desktop: 28.0,
                  largeDesktop: 36.0,
                ),
              ));

    return Align(
      alignment: alignment,
      child: ConstrainedBox(
        constraints: BoxConstraints(maxWidth: maxWidth),
        child: Padding(
          padding: effectivePadding,
          child: child,
        ),
      ),
    );
  }
}
