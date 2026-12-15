import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:google_fonts/google_fonts.dart';

import '../../../core/constants/routes.dart';
import '../../../core/providers/org_theme_provider.dart';
import '../../../core/responsive/responsive.dart';
import '../../../core/services/api_service.dart';
import '../../../core/widgets/common_header.dart';

class InterviewHistoryScreen extends ConsumerStatefulWidget {
  const InterviewHistoryScreen({super.key});

  @override
  ConsumerState<InterviewHistoryScreen> createState() => _InterviewHistoryScreenState();
}

class _InterviewHistoryScreenState extends ConsumerState<InterviewHistoryScreen> {
  final ApiService _api = ApiService();
  final TextEditingController _searchController = TextEditingController();
  String _selectedTab = 'Upcoming';
  String _searchQuery = '';
  bool _loading = true;
  List<_InterviewItem> _interviews = [];

  static const Color _bgNavy = Color(0xFF071D43);
  static const Color _cardNavy = Color(0xFF0C2B64);
  static const Color _borderNavy = Color(0xFF1E4E8C);
  static const Color _cyan = Color(0xFF27D9D3);
  static const Color _indigo = Color(0xFF6366F1);

  @override
  void initState() {
    super.initState();
    _loadInterviews();
  }

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  Future<void> _loadInterviews() async {
    setState(() => _loading = true);
    final raw = await _api.getMyInterviewHistory();
    if (!mounted) return;

    final interviews = raw.map((entry) {
      final status = (entry['status'] as String?) ?? 'BOOKED';
      final slotTime = DateTime.tryParse((entry['slotTime'] as String?) ?? '');
      return _InterviewItem(
        id: (entry['id'] as num?)?.toInt() ?? 0,
        company: (entry['companyName'] as String?) ?? 'Axisora Partner',
        role: (entry['role'] as String?) ?? 'Software Development Engineer',
        location: (entry['location'] as String?) ?? 'Online Studio (WebRTC)',
        slotTime: slotTime,
        status: status,
      );
    }).toList();

    setState(() {
      _interviews = interviews;
      _loading = false;
    });
  }

  bool get _isUpcomingTab => _selectedTab == 'Upcoming';

  List<_InterviewItem> get _filteredInterviews {
    return _interviews.where((i) {
      final matchesTab = _isUpcomingTab ? i.status == 'BOOKED' : i.status != 'BOOKED';
      if (!matchesTab) return false;
      if (_searchQuery.isEmpty) return true;
      final query = _searchQuery.toLowerCase();
      return i.company.toLowerCase().contains(query) || i.role.toLowerCase().contains(query);
    }).toList();
  }

  void _openInstantRoom() {
    final instantCode = 'AXIS-MOCK-${DateTime.now().millisecondsSinceEpoch.toString().substring(7)}';
    context.push(AppRoutes.interviewRoomFor(instantCode));
  }

  @override
  Widget build(BuildContext context) {
    final theme = ref.watch(orgThemeProvider);
    final upcomingCount = _interviews.where((i) => i.status == 'BOOKED').length;
    final completedCount = _interviews.where((i) => i.status != 'BOOKED').length;
    final interviews = _filteredInterviews;

    return Scaffold(
      backgroundColor: _bgNavy,
      appBar: const CommonHeader(title: '1-on-1 Mock Interviews'),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _openInstantRoom,
        backgroundColor: _cyan,
        foregroundColor: _bgNavy,
        elevation: 6,
        icon: const Icon(Icons.video_call_rounded, size: 22),
        label: Text(
          'Instant 1-on-1 Room',
          style: GoogleFonts.inter(fontWeight: FontWeight.bold, fontSize: 13),
        ),
      ),
      body: SafeArea(
        child: AdaptiveContentContainer(
          child: RefreshIndicator(
            color: _cyan,
            backgroundColor: _cardNavy,
            onRefresh: _loadInterviews,
            child: ListView(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 16),
              children: [
                // ── Hero Studio Banner ──
                _buildHeroBanner(context),
                const SizedBox(height: 16),

                // ── Search & Filter Controls ──
                _buildSearchAndFilters(upcomingCount, completedCount),
                const SizedBox(height: 16),

                // ── Interviews Content ──
                if (_loading)
                  const Padding(
                    padding: EdgeInsets.symmetric(vertical: 40),
                    child: Center(child: CircularProgressIndicator(color: _cyan)),
                  )
                else if (interviews.isEmpty)
                  _buildEmptyState()
                else
                  LayoutBuilder(
                    builder: (context, constraints) {
                      final isTabletOrDesktop = constraints.maxWidth >= 768;
                      if (isTabletOrDesktop) {
                        final crossAxisCount = constraints.maxWidth >= 1100 ? 3 : 2;
                        return GridView.builder(
                          shrinkWrap: true,
                          physics: const NeverScrollableScrollPhysics(),
                          gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
                            crossAxisCount: crossAxisCount,
                            crossAxisSpacing: 14,
                            mainAxisSpacing: 14,
                            mainAxisExtent: 240,
                          ),
                          itemCount: interviews.length,
                          itemBuilder: (context, index) => _buildInterviewCard(interviews[index]),
                        );
                      }
                      return Column(
                        children: interviews.map((item) => Padding(
                          padding: const EdgeInsets.only(bottom: 14),
                          child: _buildInterviewCard(item),
                        )).toList(),
                      );
                    },
                  ),
                const SizedBox(height: 60),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildHeroBanner(BuildContext context) {
    final isDesktop = MediaQuery.sizeOf(context).width >= 768;
    return Container(
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        gradient: const LinearGradient(
          colors: [_cardNavy, _bgNavy],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: _borderNavy.withOpacity(0.7)),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withOpacity(0.25),
            blurRadius: 16,
            offset: const Offset(0, 4),
          ),
        ],
      ),
      child: Row(
        children: [
          Container(
            width: 52,
            height: 52,
            decoration: BoxDecoration(
              gradient: const LinearGradient(
                colors: [_cyan, _indigo],
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
              ),
              borderRadius: BorderRadius.circular(14),
              boxShadow: [
                BoxShadow(
                  color: _cyan.withOpacity(0.35),
                  blurRadius: 10,
                  offset: const Offset(0, 2),
                ),
              ],
            ),
            child: const Icon(Icons.videocam_rounded, color: Colors.white, size: 28),
          ),
          const SizedBox(width: 16),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '1-on-1 Interview Studio',
                  style: GoogleFonts.outfit(
                    color: Colors.white,
                    fontSize: isDesktop ? 19 : 17,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  'HD WebRTC audio/video call, live shared code editor, problem bank & real-time rubric score cards.',
                  style: GoogleFonts.inter(
                    color: Colors.white70,
                    fontSize: 12,
                    height: 1.35,
                  ),
                ),
              ],
            ),
          ),
          if (isDesktop) ...[
            const SizedBox(width: 16),
            ElevatedButton.icon(
              onPressed: _openInstantRoom,
              style: ElevatedButton.styleFrom(
                backgroundColor: _cyan,
                foregroundColor: _bgNavy,
                padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 12),
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
              ),
              icon: const Icon(Icons.add_rounded, size: 18),
              label: Text(
                'New Mock Room',
                style: GoogleFonts.inter(fontWeight: FontWeight.bold, fontSize: 13),
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildSearchAndFilters(int upcomingCount, int completedCount) {
    return Column(
      children: [
        // Search bar
        Container(
          decoration: BoxDecoration(
            color: _cardNavy.withOpacity(0.7),
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: _borderNavy.withOpacity(0.6)),
          ),
          child: TextField(
            controller: _searchController,
            onChanged: (value) => setState(() => _searchQuery = value),
            style: GoogleFonts.inter(color: Colors.white, fontSize: 14),
            decoration: InputDecoration(
              hintText: 'Search by company or role...',
              hintStyle: GoogleFonts.inter(color: Colors.white54, fontSize: 13),
              prefixIcon: const Icon(Icons.search, color: _cyan, size: 20),
              suffixIcon: _searchQuery.isNotEmpty
                  ? IconButton(
                      icon: const Icon(Icons.clear, color: Colors.white54, size: 18),
                      onPressed: () {
                        _searchController.clear();
                        setState(() => _searchQuery = '');
                      },
                    )
                  : null,
              border: InputBorder.none,
              contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
            ),
          ),
        ),
        const SizedBox(height: 12),
        // Segmented Tabs
        Row(
          children: [
            Expanded(
              child: _buildTabButton(
                title: 'Upcoming ($upcomingCount)',
                isSelected: _selectedTab == 'Upcoming',
                onTap: () => setState(() => _selectedTab = 'Upcoming'),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: _buildTabButton(
                title: 'Completed ($completedCount)',
                isSelected: _selectedTab == 'Completed',
                onTap: () => setState(() => _selectedTab = 'Completed'),
              ),
            ),
          ],
        ),
      ],
    );
  }

  Widget _buildTabButton({
    required String title,
    required bool isSelected,
    required VoidCallback onTap,
  }) {
    return Material(
      color: Colors.transparent,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(12),
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: 12),
          decoration: BoxDecoration(
            color: isSelected ? _cyan : _cardNavy.withOpacity(0.8),
            borderRadius: BorderRadius.circular(12),
            border: Border.all(
              color: isSelected ? _cyan : _borderNavy.withOpacity(0.6),
            ),
            boxShadow: isSelected
                ? [
                    BoxShadow(
                      color: _cyan.withOpacity(0.3),
                      blurRadius: 8,
                      offset: const Offset(0, 2),
                    ),
                  ]
                : null,
          ),
          child: Text(
            title,
            textAlign: TextAlign.center,
            style: GoogleFonts.inter(
              color: isSelected ? _bgNavy : Colors.white70,
              fontWeight: isSelected ? FontWeight.bold : FontWeight.w600,
              fontSize: 13,
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildInterviewCard(_InterviewItem interview) {
    final isUpcoming = interview.status == 'BOOKED';

    return Container(
      decoration: BoxDecoration(
        gradient: const LinearGradient(
          colors: [_cardNavy, Color(0xFF09204A)],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: _borderNavy.withOpacity(0.6)),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withOpacity(0.2),
            blurRadius: 10,
            offset: const Offset(0, 3),
          ),
        ],
      ),
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Header Row: Avatar + Company/Role + Status Badge
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                width: 40,
                height: 40,
                decoration: BoxDecoration(
                  gradient: const LinearGradient(
                    colors: [_cyan, _indigo],
                    begin: Alignment.topLeft,
                    end: Alignment.bottomRight,
                  ),
                  borderRadius: BorderRadius.circular(10),
                ),
                alignment: Alignment.center,
                child: Text(
                  interview.company.isNotEmpty ? interview.company[0].toUpperCase() : 'A',
                  style: GoogleFonts.outfit(
                    color: Colors.white,
                    fontWeight: FontWeight.bold,
                    fontSize: 18,
                  ),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      interview.company,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: GoogleFonts.outfit(
                        color: Colors.white,
                        fontWeight: FontWeight.bold,
                        fontSize: 15.5,
                      ),
                    ),
                    if (interview.role.isNotEmpty) ...[
                      const SizedBox(height: 2),
                      Text(
                        interview.role,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: GoogleFonts.inter(
                          color: const Color(0xFFA5B4FC),
                          fontSize: 12,
                          fontWeight: FontWeight.w500,
                        ),
                      ),
                    ],
                  ],
                ),
              ),
              const SizedBox(width: 8),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                decoration: BoxDecoration(
                  color: isUpcoming ? const Color(0xFF10B981).withOpacity(0.18) : const Color(0xFF3B82F6).withOpacity(0.18),
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(
                    color: isUpcoming ? const Color(0xFF10B981).withOpacity(0.5) : const Color(0xFF3B82F6).withOpacity(0.5),
                  ),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Container(
                      width: 6,
                      height: 6,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        color: isUpcoming ? const Color(0xFF10B981) : const Color(0xFF3B82F6),
                      ),
                    ),
                    const SizedBox(width: 5),
                    Text(
                      _statusLabel(interview.status),
                      style: GoogleFonts.inter(
                        color: isUpcoming ? const Color(0xFF34D399) : const Color(0xFF60A5FA),
                        fontWeight: FontWeight.bold,
                        fontSize: 11,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),

          // Date & Time Chips
          Row(
            children: [
              const Icon(Icons.calendar_today_rounded, size: 14, color: _cyan),
              const SizedBox(width: 6),
              Text(
                _formatDate(interview.slotTime),
                style: GoogleFonts.inter(color: Colors.white70, fontSize: 12),
              ),
              const SizedBox(width: 14),
              const Icon(Icons.access_time_rounded, size: 14, color: Color(0xFFF59E0B)),
              const SizedBox(width: 6),
              Text(
                _formatTime(interview.slotTime),
                style: GoogleFonts.inter(color: Colors.white70, fontSize: 12),
              ),
            ],
          ),
          const SizedBox(height: 8),

          // Location info
          Row(
            children: [
              const Icon(Icons.videocam_outlined, size: 14, color: Colors.white54),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  interview.location.isNotEmpty ? interview.location : 'WebRTC Live Studio',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: GoogleFonts.inter(color: Colors.white54, fontSize: 11.5),
                ),
              ),
            ],
          ),
          const Spacer(),

          // Action Button
          SizedBox(
            width: double.infinity,
            height: 42,
            child: ElevatedButton.icon(
              onPressed: () {
                context.push(AppRoutes.interviewRoomFor('AXIS-INT-${interview.id}'));
              },
              style: ElevatedButton.styleFrom(
                backgroundColor: isUpcoming ? _cyan : const Color(0xFF1E3A8A),
                foregroundColor: isUpcoming ? _bgNavy : Colors.white,
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                elevation: isUpcoming ? 3 : 0,
                padding: const EdgeInsets.symmetric(horizontal: 14),
              ),
              icon: Icon(
                isUpcoming ? Icons.videocam_rounded : Icons.history_rounded,
                size: 17,
              ),
              label: Text(
                isUpcoming ? 'Join 1-on-1 Studio' : 'Revisit Studio',
                style: GoogleFonts.inter(
                  fontWeight: FontWeight.bold,
                  fontSize: 13,
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildEmptyState() {
    return Container(
      padding: const EdgeInsets.all(32),
      decoration: BoxDecoration(
        color: _cardNavy.withOpacity(0.5),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: _borderNavy.withOpacity(0.4)),
      ),
      child: Column(
        children: [
          Container(
            width: 56,
            height: 56,
            decoration: BoxDecoration(
              color: _cyan.withOpacity(0.12),
              shape: BoxShape.circle,
            ),
            child: const Icon(Icons.videocam_off_rounded, color: _cyan, size: 28),
          ),
          const SizedBox(height: 14),
          Text(
            _isUpcomingTab ? 'No Upcoming 1-on-1 Interviews' : 'No Completed Interviews Yet',
            style: GoogleFonts.outfit(
              color: Colors.white,
              fontSize: 16,
              fontWeight: FontWeight.bold,
            ),
          ),
          const SizedBox(height: 6),
          Text(
            _isUpcomingTab
                ? 'Book interview slots directly from active Placement Drives or start an Instant Mock Room anytime.'
                : 'Completed interview evaluations, feedback notes, and recordings will appear here.',
            textAlign: TextAlign.center,
            style: GoogleFonts.inter(
              color: Colors.white54,
              fontSize: 12.5,
              height: 1.4,
            ),
          ),
          const SizedBox(height: 18),
          ElevatedButton.icon(
            onPressed: _openInstantRoom,
            style: ElevatedButton.styleFrom(
              backgroundColor: _cyan,
              foregroundColor: _bgNavy,
              padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 11),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
            ),
            icon: const Icon(Icons.video_call_rounded, size: 18),
            label: Text(
              'Start Instant Mock Room',
              style: GoogleFonts.inter(fontWeight: FontWeight.bold, fontSize: 13),
            ),
          ),
        ],
      ),
    );
  }

  String _statusLabel(String status) {
    switch (status) {
      case 'BOOKED':
        return 'Upcoming';
      case 'COMPLETED':
        return 'Completed';
      case 'CANCELLED':
        return 'Cancelled';
      default:
        return status;
    }
  }

  String _formatDate(DateTime? dt) {
    if (dt == null) return '-';
    return '${dt.day.toString().padLeft(2, '0')} ${_monthName(dt.month)} ${dt.year}';
  }

  String _formatTime(DateTime? dt) {
    if (dt == null) return '-';
    final hour = dt.hour > 12 ? dt.hour - 12 : (dt.hour == 0 ? 12 : dt.hour);
    final period = dt.hour >= 12 ? 'PM' : 'AM';
    return '${hour.toString().padLeft(2, '0')}:${dt.minute.toString().padLeft(2, '0')} $period';
  }

  String _monthName(int m) {
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    return (m >= 1 && m <= 12) ? months[m - 1] : '';
  }
}

class _InterviewItem {
  final int id;
  final String company;
  final String role;
  final String location;
  final DateTime? slotTime;
  final String status;

  _InterviewItem({
    required this.id,
    required this.company,
    required this.role,
    required this.location,
    required this.slotTime,
    required this.status,
  });
}
