import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import '../constants/routes.dart';
import '../providers/data_providers.dart';
import '../utils/avatar_utils.dart';

/// Provider to persist sidebar collapsed state on desktop/tablet
final desktopSidebarCollapsedProvider = StateProvider<bool>((ref) => false);

class NavItemData {
  final String route;
  final IconData icon;
  final String label;
  final Color iconColor;
  final String? badge;

  const NavItemData({
    required this.route,
    required this.icon,
    required this.label,
    required this.iconColor,
    this.badge,
  });
}

class NavSectionData {
  final String title;
  final List<NavItemData> items;

  const NavSectionData({
    required this.title,
    required this.items,
  });
}

/// A professional, collapsible sidebar for Desktop and Tablet viewports.
class AdaptiveSidebar extends ConsumerWidget {
  final bool isCollapsed;
  final VoidCallback onToggleCollapse;

  const AdaptiveSidebar({
    super.key,
    required this.isCollapsed,
    required this.onToggleCollapse,
  });

  static const List<NavSectionData> sections = [
    NavSectionData(
      title: 'MAIN',
      items: [
        NavItemData(
          route: AppRoutes.home,
          icon: Icons.dashboard_rounded,
          label: 'Dashboard',
          iconColor: Color(0xFF38BDF8),
        ),
        NavItemData(
          route: AppRoutes.courses,
          icon: Icons.menu_book_rounded,
          label: 'Courses',
          iconColor: Color(0xFFA855F7),
        ),
        NavItemData(
          route: AppRoutes.playground,
          icon: Icons.terminal_rounded,
          label: 'Playground',
          iconColor: Color(0xFF22D3EE),
          badge: 'IDE',
        ),
        NavItemData(
          route: AppRoutes.placementDrives,
          icon: Icons.work_rounded,
          label: 'Placements',
          iconColor: Color(0xFF3B82F6),
        ),
        NavItemData(
          route: AppRoutes.calendar,
          icon: Icons.calendar_month_rounded,
          label: 'Calendar',
          iconColor: Color(0xFFF59E0B),
        ),
      ],
    ),
    NavSectionData(
      title: 'ACADEMICS',
      items: [
        NavItemData(
          route: AppRoutes.assignments,
          icon: Icons.assignment_rounded,
          label: 'Assignments',
          iconColor: Color(0xFFEC4899),
        ),
        NavItemData(
          route: AppRoutes.exams,
          icon: Icons.quiz_rounded,
          label: 'Exams',
          iconColor: Color(0xFF6366F1),
        ),
        NavItemData(
          route: AppRoutes.attendance,
          icon: Icons.insights_rounded,
          label: 'Attendance',
          iconColor: Color(0xFF10B981),
        ),
        NavItemData(
          route: '/notes/0',
          icon: Icons.edit_note_rounded,
          label: 'Notes',
          iconColor: Color(0xFFF97316),
        ),
      ],
    ),
    NavSectionData(
      title: 'CAREER & PRACTICE',
      items: [
        NavItemData(
          route: AppRoutes.interviewHistory,
          icon: Icons.videocam_rounded,
          label: '1-1 Interview',
          iconColor: Color(0xFF06B6D4),
        ),
        NavItemData(
          route: AppRoutes.playground,
          icon: Icons.code_rounded,
          label: 'Coding Platform',
          iconColor: Color(0xFF22D3EE),
        ),
        NavItemData(
          route: AppRoutes.companyQuestions,
          icon: Icons.business_center_rounded,
          label: 'Company Q&A',
          iconColor: Color(0xFF8B5CF6),
        ),
        NavItemData(
          route: AppRoutes.qa,
          icon: Icons.forum_rounded,
          label: 'Q&A Forum',
          iconColor: Color(0xFF14B8A6),
        ),
        NavItemData(
          route: AppRoutes.dailyChallenge,
          icon: Icons.bolt_rounded,
          label: 'Daily Challenge',
          iconColor: Color(0xFFEAB308),
        ),
        NavItemData(
          route: AppRoutes.certificates,
          icon: Icons.verified_rounded,
          label: 'Certificates',
          iconColor: Color(0xFFF59E0B),
        ),
      ],
    ),
    NavSectionData(
      title: 'ACCOUNT & SYSTEM',
      items: [
        NavItemData(
          route: AppRoutes.leaderboard,
          icon: Icons.emoji_events_rounded,
          label: 'Leaderboard',
          iconColor: Color(0xFFFACC15),
        ),
        NavItemData(
          route: AppRoutes.bookmarks,
          icon: Icons.bookmark_rounded,
          label: 'Bookmarks',
          iconColor: Color(0xFF38BDF8),
        ),
        NavItemData(
          route: AppRoutes.settings,
          icon: Icons.settings_rounded,
          label: 'Settings',
          iconColor: Color(0xFF94A3B8),
        ),
        NavItemData(
          route: AppRoutes.profile,
          icon: Icons.person_rounded,
          label: 'Profile',
          iconColor: Color(0xFF27D9D3),
        ),
      ],
    ),
  ];

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final theme = ref.watch(orgThemeProvider);
    final orgName = ref.watch(orgNameProvider).valueOrNull ?? 'Axisora Forge';
    final profile = ref.watch(userProfileProvider).valueOrNull;
    final rawName = (profile?['name'] as String?)?.trim();
    final displayName = rawName == null || rawName.isEmpty ? 'Student' : rawName;
    final batchName = (profile?['batchName'] as String?) ?? 'Forge Academy';

    final currentUri = GoRouterState.of(context).uri.toString();
    final sidebarWidth = isCollapsed ? 76.0 : 260.0;

    return AnimatedContainer(
      duration: const Duration(milliseconds: 240),
      curve: Curves.easeInOutCubic,
      width: sidebarWidth,
      height: double.infinity,
      decoration: BoxDecoration(
        color: const Color(0xFF051838),
        border: Border(
          right: BorderSide(
            color: Colors.white.withValues(alpha: 0.08),
            width: 1.0,
          ),
        ),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.35),
            blurRadius: 16,
            offset: const Offset(4, 0),
          ),
        ],
      ),
      child: Column(
        children: [
          // 1. Branding Header with Logo & Collapse toggle
          _buildBrandHeader(context, orgName, isCollapsed),

          // 2. Navigation List
          Expanded(
            child: ListView(
              padding: EdgeInsets.symmetric(
                horizontal: isCollapsed ? 8.0 : 12.0,
                vertical: 12.0,
              ),
              children: [
                for (final section in sections) ...[
                  if (!isCollapsed)
                    Padding(
                      padding: const EdgeInsets.fromLTRB(14, 16, 14, 8),
                      child: Text(
                        section.title,
                        style: TextStyle(
                          color: Colors.white.withValues(alpha: 0.40),
                          fontSize: 10.5,
                          fontWeight: FontWeight.w700,
                          letterSpacing: 1.2,
                        ),
                      ),
                    )
                  else
                    Padding(
                      padding: const EdgeInsets.symmetric(vertical: 8),
                      child: Divider(
                        color: Colors.white.withValues(alpha: 0.08),
                        height: 1,
                      ),
                    ),
                  for (final item in section.items)
                    _buildNavItem(
                      context: context,
                      item: item,
                      isActive: _isItemActive(currentUri, item.route),
                      isCollapsed: isCollapsed,
                      accentColor: theme.accent,
                    ),
                ],
              ],
            ),
          ),

          // 3. Bottom User Profile & Collapse Action
          _buildBottomProfileTile(
            context: context,
            name: displayName,
            batch: batchName,
            isCollapsed: isCollapsed,
            onToggleCollapse: onToggleCollapse,
          ),
        ],
      ),
    );
  }

  bool _isItemActive(String currentUri, String route) {
    if (route == AppRoutes.home) {
      return currentUri == AppRoutes.home || currentUri == '/' || currentUri.startsWith('/home?');
    }
    if (route == '/notes/0') {
      return currentUri.startsWith('/notes');
    }
    return currentUri.startsWith(route);
  }

  Widget _buildBrandHeader(BuildContext context, String orgName, bool collapsed) {
    return Container(
      height: 72,
      padding: EdgeInsets.symmetric(horizontal: collapsed ? 12 : 16),
      decoration: BoxDecoration(
        border: Border(
          bottom: BorderSide(
            color: Colors.white.withValues(alpha: 0.08),
            width: 1.0,
          ),
        ),
      ),
      child: Row(
        mainAxisAlignment: collapsed ? MainAxisAlignment.center : MainAxisAlignment.spaceBetween,
        children: [
          InkWell(
            onTap: () => context.go(AppRoutes.home),
            borderRadius: BorderRadius.circular(12),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Container(
                  width: 42,
                  height: 42,
                  decoration: BoxDecoration(
                    gradient: const LinearGradient(
                      colors: [Color(0xFF27D9D3), Color(0xFF8B4DFF)],
                      begin: Alignment.topLeft,
                      end: Alignment.bottomRight,
                    ),
                    borderRadius: BorderRadius.circular(12),
                    boxShadow: [
                      BoxShadow(
                        color: const Color(0xFF27D9D3).withValues(alpha: 0.35),
                        blurRadius: 12,
                        offset: const Offset(0, 2),
                      ),
                    ],
                  ),
                  child: const Center(
                    child: Icon(
                      Icons.auto_stories_rounded,
                      color: Colors.white,
                      size: 22,
                    ),
                  ),
                ),
                if (!collapsed) ...[
                  const SizedBox(width: 12),
                  Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        orgName,
                        style: const TextStyle(
                          color: Colors.white,
                          fontSize: 16,
                          fontWeight: FontWeight.w800,
                          letterSpacing: 0.4,
                        ),
                      ),
                      const SizedBox(height: 2),
                      Row(
                        children: [
                          Container(
                            width: 6,
                            height: 6,
                            decoration: const BoxDecoration(
                              color: Color(0xFF10B981),
                              shape: BoxShape.circle,
                            ),
                          ),
                          const SizedBox(width: 5),
                          Text(
                            'LMS PLATFORM',
                            style: TextStyle(
                              color: Colors.white.withValues(alpha: 0.55),
                              fontSize: 9.5,
                              fontWeight: FontWeight.w700,
                              letterSpacing: 1.1,
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ],
              ],
            ),
          ),
          if (!collapsed)
            IconButton(
              icon: Icon(
                Icons.menu_open_rounded,
                color: Colors.white.withValues(alpha: 0.70),
                size: 20,
              ),
              tooltip: 'Collapse sidebar',
              onPressed: onToggleCollapse,
            ),
        ],
      ),
    );
  }

  Widget _buildNavItem({
    required BuildContext context,
    required NavItemData item,
    required bool isActive,
    required bool isCollapsed,
    required Color accentColor,
  }) {
    final activeBg = const Color(0xFF27D9D3).withValues(alpha: 0.15);
    final activeBorder = const Color(0xFF27D9D3).withValues(alpha: 0.65);

    Widget navButton = _SidebarItemButton(
      isActive: isActive,
      isCollapsed: isCollapsed,
      item: item,
      activeBg: activeBg,
      activeBorder: activeBorder,
      onTap: () => context.go(item.route),
    );

    if (isCollapsed) {
      return Tooltip(
        message: item.label,
        preferBelow: false,
        verticalOffset: 20,
        child: navButton,
      );
    }
    return navButton;
  }

  Widget _buildBottomProfileTile({
    required BuildContext context,
    required String name,
    required String batch,
    required bool isCollapsed,
    required VoidCallback onToggleCollapse,
  }) {
    return Container(
      padding: EdgeInsets.symmetric(
        horizontal: isCollapsed ? 8 : 12,
        vertical: 12,
      ),
      decoration: BoxDecoration(
        color: const Color(0xFF031128),
        border: Border(
          top: BorderSide(
            color: Colors.white.withValues(alpha: 0.08),
            width: 1.0,
          ),
        ),
      ),
      child: isCollapsed
          ? Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Tooltip(
                  message: '$name ($batch)',
                  child: InkWell(
                    onTap: () => context.go(AppRoutes.profile),
                    customBorder: const CircleBorder(),
                    child: CircleAvatar(
                      radius: 18,
                      backgroundColor: const Color(0xFF27D9D3).withValues(alpha: 0.25),
                      child: Text(
                        AvatarUtils.initialsFor(name),
                        style: const TextStyle(
                          color: Color(0xFF27D9D3),
                          fontSize: 13,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ),
                  ),
                ),
                const SizedBox(height: 8),
                IconButton(
                  icon: const Icon(
                    Icons.chevron_right_rounded,
                    color: Colors.white70,
                    size: 22,
                  ),
                  tooltip: 'Expand sidebar',
                  onPressed: onToggleCollapse,
                ),
              ],
            )
          : Row(
              children: [
                InkWell(
                  onTap: () => context.go(AppRoutes.profile),
                  customBorder: const CircleBorder(),
                  child: CircleAvatar(
                    radius: 20,
                    backgroundColor: const Color(0xFF27D9D3).withValues(alpha: 0.25),
                    child: Text(
                      AvatarUtils.initialsFor(name),
                      style: const TextStyle(
                        color: Color(0xFF27D9D3),
                        fontSize: 14,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(
                        name,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                          color: Colors.white,
                          fontSize: 13.5,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      const SizedBox(height: 1),
                      Text(
                        batch,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                          color: Colors.white.withValues(alpha: 0.55),
                          fontSize: 11,
                        ),
                      ),
                    ],
                  ),
                ),
                IconButton(
                  icon: Icon(
                    Icons.settings_outlined,
                    color: Colors.white.withValues(alpha: 0.65),
                    size: 19,
                  ),
                  tooltip: 'Settings',
                  onPressed: () => context.go(AppRoutes.settings),
                ),
              ],
            ),
    );
  }
}

class _SidebarItemButton extends StatefulWidget {
  final bool isActive;
  final bool isCollapsed;
  final NavItemData item;
  final Color activeBg;
  final Color activeBorder;
  final VoidCallback onTap;

  const _SidebarItemButton({
    required this.isActive,
    required this.isCollapsed,
    required this.item,
    required this.activeBg,
    required this.activeBorder,
    required this.onTap,
  });

  @override
  State<_SidebarItemButton> createState() => _SidebarItemButtonState();
}

class _SidebarItemButtonState extends State<_SidebarItemButton> {
  bool _isHovered = false;

  @override
  Widget build(BuildContext context) {
    final effectiveBg = widget.isActive
        ? widget.activeBg
        : (_isHovered
            ? Colors.white.withValues(alpha: 0.06)
            : Colors.transparent);

    final effectiveBorder = widget.isActive
        ? widget.activeBorder
        : (_isHovered
            ? Colors.white.withValues(alpha: 0.12)
            : Colors.transparent);

    final textColor = widget.isActive
        ? Colors.white
        : (_isHovered ? Colors.white.withValues(alpha: 0.95) : Colors.white.withValues(alpha: 0.75));

    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 2.5),
      child: MouseRegion(
        cursor: SystemMouseCursors.click,
        onEnter: (_) => setState(() => _isHovered = true),
        onExit: (_) => setState(() => _isHovered = false),
        child: GestureDetector(
          onTap: widget.onTap,
          behavior: HitTestBehavior.opaque,
          child: AnimatedContainer(
            duration: const Duration(milliseconds: 160),
            padding: EdgeInsets.symmetric(
              horizontal: widget.isCollapsed ? 12 : 14,
              vertical: 10,
            ),
            decoration: BoxDecoration(
              color: effectiveBg,
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: effectiveBorder, width: 1.0),
              boxShadow: widget.isActive
                  ? [
                      BoxShadow(
                        color: const Color(0xFF27D9D3).withValues(alpha: 0.18),
                        blurRadius: 8,
                        offset: const Offset(0, 2),
                      ),
                    ]
                  : null,
            ),
            child: Row(
              mainAxisAlignment: widget.isCollapsed
                  ? MainAxisAlignment.center
                  : MainAxisAlignment.start,
              children: [
                Icon(
                  widget.item.icon,
                  color: widget.isActive ? const Color(0xFF27D9D3) : widget.item.iconColor,
                  size: 21,
                ),
                if (!widget.isCollapsed) ...[
                  const SizedBox(width: 12),
                  Expanded(
                    child: Text(
                      widget.item.label,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        color: textColor,
                        fontSize: 13.5,
                        fontWeight: widget.isActive ? FontWeight.w700 : FontWeight.w500,
                      ),
                    ),
                  ),
                  if (widget.item.badge != null)
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                      decoration: BoxDecoration(
                        color: const Color(0xFFEAB308),
                        borderRadius: BorderRadius.circular(10),
                      ),
                      child: Text(
                        widget.item.badge!,
                        style: const TextStyle(
                          color: Color(0xFF0F172A),
                          fontSize: 10,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                    ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}
