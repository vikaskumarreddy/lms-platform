import 'dart:ui';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

/// A card tailored for the Axisora Forge dark aesthetic with:
/// - Smooth hover lift effect and glowing border on desktop/web
/// - Glassmorphism blur and dark navy gradient
/// - Proper mouse cursor and accessibility
class ResponsiveCard extends StatefulWidget {
  final Widget child;
  final VoidCallback? onTap;
  final EdgeInsetsGeometry? padding;
  final double borderRadius;
  final Color? backgroundColor;
  final Color? borderColor;
  final bool enableHover;
  final double? width;
  final double? height;

  const ResponsiveCard({
    super.key,
    required this.child,
    this.onTap,
    this.padding,
    this.borderRadius = 18.0,
    this.backgroundColor,
    this.borderColor,
    this.enableHover = true,
    this.width,
    this.height,
  });

  @override
  State<ResponsiveCard> createState() => _ResponsiveCardState();
}

class _ResponsiveCardState extends State<ResponsiveCard> {
  bool _isHovered = false;

  @override
  Widget build(BuildContext context) {
    final baseBg = widget.backgroundColor ?? const Color(0xFF0C2B64).withValues(alpha: 0.85);
    final baseBorder = widget.borderColor ?? const Color(0xFF27D9D3).withValues(alpha: 0.22);

    final effectiveBg = _isHovered
        ? Color.alphaBlend(Colors.white.withValues(alpha: 0.05), baseBg)
        : baseBg;

    final effectiveBorder = _isHovered
        ? const Color(0xFF27D9D3).withValues(alpha: 0.70)
        : baseBorder;

    final cardContent = AnimatedContainer(
      duration: const Duration(milliseconds: 200),
      curve: Curves.easeOutCubic,
      width: widget.width,
      height: widget.height,
      transform: _isHovered
          ? Matrix4.translationValues(0, -3.5, 0)
          : Matrix4.identity(),
      decoration: BoxDecoration(
        color: effectiveBg,
        borderRadius: BorderRadius.circular(widget.borderRadius),
        border: Border.all(color: effectiveBorder, width: 1.2),
        boxShadow: [
          if (_isHovered) ...[
            BoxShadow(
              color: const Color(0xFF27D9D3).withValues(alpha: 0.22),
              blurRadius: 18,
              offset: const Offset(0, 8),
            ),
            BoxShadow(
              color: Colors.black.withValues(alpha: 0.45),
              blurRadius: 12,
              offset: const Offset(0, 4),
            ),
          ] else ...[
            BoxShadow(
              color: Colors.black.withValues(alpha: 0.35),
              blurRadius: 10,
              offset: const Offset(0, 4),
            ),
          ],
        ],
      ),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(widget.borderRadius),
        child: BackdropFilter(
          filter: ImageFilter.blur(sigmaX: 12, sigmaY: 12),
          child: Padding(
            padding: widget.padding ?? const EdgeInsets.all(18.0),
            child: widget.child,
          ),
        ),
      ),
    );

    if (widget.onTap != null) {
      return MouseRegion(
        cursor: SystemMouseCursors.click,
        onEnter: widget.enableHover ? (_) => setState(() => _isHovered = true) : null,
        onExit: widget.enableHover ? (_) => setState(() => _isHovered = false) : null,
        child: GestureDetector(
          onTap: widget.onTap,
          behavior: HitTestBehavior.opaque,
          child: cardContent,
        ),
      );
    }

    if (widget.enableHover && (kIsWeb || defaultTargetPlatform == TargetPlatform.windows || defaultTargetPlatform == TargetPlatform.macOS || defaultTargetPlatform == TargetPlatform.linux)) {
      return MouseRegion(
        onEnter: (_) => setState(() => _isHovered = true),
        onExit: (_) => setState(() => _isHovered = false),
        child: cardContent,
      );
    }

    return cardContent;
  }
}
