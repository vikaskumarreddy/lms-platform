import 'dart:ui';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import '../constants/routes.dart';
import '../providers/data_providers.dart';
import '../utils/avatar_utils.dart';

/// A sleek top header bar for Desktop & Tablet viewports.
class DesktopTopHeader extends ConsumerWidget {
  final String title;
  final String? subtitle;
  final List<Widget>? actions;
  final bool showSearch;

  const DesktopTopHeader({
    super.key,
    required this.title,
    this.subtitle,
    this.actions,
    this.showSearch = true,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final theme = ref.watch(orgThemeProvider);
    final profile = ref.watch(userProfileProvider).valueOrNull;
    final rawName = (profile?['name'] as String?)?.trim();
    final displayName = rawName == null || rawName.isEmpty ? 'Student' : rawName;

    return ClipRect(
      child: BackdropFilter(
        filter: ImageFilter.blur(sigmaX: 16, sigmaY: 16),
        child: Container(
          height: 68,
          padding: const EdgeInsets.symmetric(horizontal: 24),
          decoration: BoxDecoration(
            color: const Color(0xFF071D43).withValues(alpha: 0.92),
            border: Border(
              bottom: BorderSide(
                color: Colors.white.withValues(alpha: 0.08),
                width: 1.0,
              ),
            ),
          ),
          child: Row(
            children: [
              // Page Title & Subtitle
              Expanded(
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Text(
                          title,
                          style: const TextStyle(
                            color: Colors.white,
                            fontSize: 19,
                            fontWeight: FontWeight.w800,
                            letterSpacing: 0.3,
                          ),
                        ),
                        if (subtitle != null && subtitle!.isNotEmpty) ...[
                          const SizedBox(width: 8),
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                            decoration: BoxDecoration(
                              color: const Color(0xFF27D9D3).withValues(alpha: 0.15),
                              borderRadius: BorderRadius.circular(6),
                              border: Border.all(
                                color: const Color(0xFF27D9D3).withValues(alpha: 0.4),
                                width: 0.8,
                              ),
                            ),
                            child: Text(
                              subtitle!.toUpperCase(),
                              style: const TextStyle(
                                color: Color(0xFF27D9D3),
                                fontSize: 10,
                                fontWeight: FontWeight.w700,
                                letterSpacing: 0.8,
                              ),
                            ),
                          ),
                        ],
                      ],
                    ),
                  ],
                ),
              ),

              // Search bar shortcut (Desktop)
              if (showSearch)
                Padding(
                  padding: const EdgeInsets.only(right: 16),
                  child: MouseRegion(
                    cursor: SystemMouseCursors.click,
                    child: GestureDetector(
                      onTap: () => context.go(AppRoutes.search),
                      child: Container(
                        width: 220,
                        height: 38,
                        padding: const EdgeInsets.symmetric(horizontal: 12),
                        decoration: BoxDecoration(
                          color: Colors.white.withValues(alpha: 0.06),
                          borderRadius: BorderRadius.circular(10),
                          border: Border.all(
                            color: Colors.white.withValues(alpha: 0.12),
                            width: 1.0,
                          ),
                        ),
                        child: Row(
                          children: [
                            Icon(
                              Icons.search_rounded,
                              color: Colors.white.withValues(alpha: 0.5),
                              size: 18,
                            ),
                            const SizedBox(width: 8),
                            Text(
                              'Search anything...',
                              style: TextStyle(
                                color: Colors.white.withValues(alpha: 0.45),
                                fontSize: 12.5,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                ),

              // Custom page actions
              if (actions != null) ...actions!,

              // Notifications Action
              MouseRegion(
                cursor: SystemMouseCursors.click,
                child: Tooltip(
                  message: 'Notifications',
                  child: InkWell(
                    onTap: () => context.go(AppRoutes.notifications),
                    borderRadius: BorderRadius.circular(10),
                    child: Container(
                      width: 38,
                      height: 38,
                      decoration: BoxDecoration(
                        color: Colors.white.withValues(alpha: 0.08),
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(
                          color: Colors.white.withValues(alpha: 0.12),
                          width: 1.0,
                        ),
                      ),
                      child: const Center(
                        child: Icon(
                          Icons.notifications_outlined,
                          color: Colors.white,
                          size: 19,
                        ),
                      ),
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 12),

              // Profile Avatar
              MouseRegion(
                cursor: SystemMouseCursors.click,
                child: Tooltip(
                  message: displayName,
                  child: InkWell(
                    onTap: () => context.go(AppRoutes.profile),
                    customBorder: const CircleBorder(),
                    child: CircleAvatar(
                      radius: 19,
                      backgroundColor: theme.accent.withValues(alpha: 0.25),
                      child: Text(
                        AvatarUtils.initialsFor(displayName),
                        style: TextStyle(
                          color: theme.accent,
                          fontSize: 13,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
