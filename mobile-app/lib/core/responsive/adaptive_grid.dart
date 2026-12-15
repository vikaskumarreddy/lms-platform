import 'package:flutter/material.dart';
import 'responsive_breakpoints.dart';

/// A responsive grid that automatically calculates column count or accepts
/// responsive configuration for mobile, tablet, and desktop viewports.
class AdaptiveGrid extends StatelessWidget {
  final List<Widget> children;
  final double maxCrossAxisExtent;
  final double spacing;
  final double runSpacing;
  final double childAspectRatio;
  final int? mobileColumns;
  final int? tabletColumns;
  final int? desktopColumns;
  final int? largeDesktopColumns;
  final ScrollPhysics? physics;
  final bool shrinkWrap;
  final EdgeInsetsGeometry? padding;

  const AdaptiveGrid({
    super.key,
    required this.children,
    this.maxCrossAxisExtent = 380.0,
    this.spacing = 16.0,
    this.runSpacing = 16.0,
    this.childAspectRatio = 1.0,
    this.mobileColumns,
    this.tabletColumns,
    this.desktopColumns,
    this.largeDesktopColumns,
    this.physics,
    this.shrinkWrap = false,
    this.padding,
  });

  @override
  Widget build(BuildContext context) {
    // If explicit column counts are defined, use them; otherwise use maxCrossAxisExtent
    final hasExplicitColumns = mobileColumns != null ||
        tabletColumns != null ||
        desktopColumns != null;

    if (hasExplicitColumns) {
      final columns = context.responsiveValue<int>(
        mobile: mobileColumns ?? 1,
        smallTablet: mobileColumns != null && mobileColumns! > 1 ? mobileColumns! : 2,
        tablet: tabletColumns ?? 2,
        desktop: desktopColumns ?? 3,
        largeDesktop: largeDesktopColumns ?? (desktopColumns != null ? desktopColumns! + 1 : 4),
      );

      return GridView.count(
        crossAxisCount: columns,
        crossAxisSpacing: spacing,
        mainAxisSpacing: runSpacing,
        childAspectRatio: childAspectRatio,
        physics: physics,
        shrinkWrap: shrinkWrap,
        padding: padding,
        children: children,
      );
    }

    return GridView.builder(
      gridDelegate: SliverGridDelegateWithMaxCrossAxisExtent(
        maxCrossAxisExtent: maxCrossAxisExtent,
        crossAxisSpacing: spacing,
        mainAxisSpacing: runSpacing,
        childAspectRatio: childAspectRatio,
      ),
      physics: physics,
      shrinkWrap: shrinkWrap,
      padding: padding,
      itemCount: children.length,
      itemBuilder: (context, index) => children[index],
    );
  }
}
