import 'package:flutter/material.dart';
import 'responsive_breakpoints.dart';
import 'adaptive_content_container.dart';

/// A versatile responsive scaffold that provides sensible defaults across
/// mobile, tablet, desktop, and ultrawide viewports.
class ResponsiveScaffold extends StatelessWidget {
  final Widget body;
  final PreferredSizeWidget? appBar;
  final Widget? floatingActionButton;
  final Color? backgroundColor;
  final bool constrainContent;
  final double maxContentWidth;
  final EdgeInsetsGeometry? padding;
  final Widget? bottomNavigationBar;
  final Widget? drawer;

  const ResponsiveScaffold({
    super.key,
    required this.body,
    this.appBar,
    this.floatingActionButton,
    this.backgroundColor,
    this.constrainContent = true,
    this.maxContentWidth = ResponsiveBreakpoints.maxContentWidth,
    this.padding,
    this.bottomNavigationBar,
    this.drawer,
  });

  @override
  Widget build(BuildContext context) {
    Widget content = body;
    if (constrainContent && !context.isMobile) {
      content = AdaptiveContentContainer(
        maxWidth: maxContentWidth,
        padding: padding,
        child: body,
      );
    } else if (padding != null) {
      content = Padding(padding: padding!, child: body);
    }

    return Scaffold(
      backgroundColor: backgroundColor ?? const Color(0xFF071D43),
      appBar: appBar,
      drawer: drawer,
      floatingActionButton: floatingActionButton,
      bottomNavigationBar: context.isMobile ? bottomNavigationBar : null,
      body: content,
    );
  }
}
