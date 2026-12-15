import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';
import 'package:lms_student_app/core/providers/playground_provider.dart';
import 'package:lms_student_app/core/responsive/adaptive_content_container.dart';
import 'package:lms_student_app/core/responsive/responsive_breakpoints.dart';
import 'package:lms_student_app/core/widgets/common_header.dart';
import 'package:lms_student_app/data/models/playground_program_model.dart';
import 'widgets/playground_editor_view.dart';

class PlaygroundScreen extends ConsumerStatefulWidget {
  const PlaygroundScreen({super.key});

  @override
  ConsumerState<PlaygroundScreen> createState() => _PlaygroundScreenState();
}

class _PlaygroundScreenState extends ConsumerState<PlaygroundScreen> {
  PlaygroundProgramModel? _activeProgram;
  String _searchQuery = '';
  String _selectedFilter = 'ALL'; // 'ALL', 'JAVA', 'PYTHON'

  static const _kNavy = Color(0xFF071D43);
  static const _kSurface = Color(0xFF0C2B64);
  static const _kBorder = Color(0xFF1E4E8C);
  static const _kCyan = Color(0xFF27D9D3);
  static const _kGreen = Color(0xFF10B981);
  static const _kPurple = Color(0xFF6366F1);
  static const _kRed = Color(0xFFEF4444);

  void _openNewProgram() {
    setState(() {
      _activeProgram = PlaygroundProgramModel(
        id: 'prog_${DateTime.now().millisecondsSinceEpoch}',
        title: 'Untitled Program',
        language: 'JAVA',
        code: PlaygroundProgramModel.defaultJavaTemplate,
        customInput: '',
        createdAt: DateTime.now(),
        updatedAt: DateTime.now(),
      );
    });
  }

  void _openSavedProgram(PlaygroundProgramModel program) {
    setState(() {
      _activeProgram = program;
    });
  }

  void _deleteProgram(PlaygroundProgramModel program) {
    showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: _kSurface,
        shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(16),
            side: const BorderSide(color: _kBorder)),
        title: const Text('Delete Program?',
            style: TextStyle(color: Colors.white, fontWeight: FontWeight.bold)),
        content: Text(
          'Are you sure you want to delete "${program.title}"? This cannot be undone.',
          style: const TextStyle(color: Colors.white70),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel', style: TextStyle(color: Colors.white54)),
          ),
          ElevatedButton(
            style: ElevatedButton.styleFrom(
                backgroundColor: _kRed, foregroundColor: Colors.white),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Delete',
                style: TextStyle(fontWeight: FontWeight.bold)),
          ),
        ],
      ),
    ).then((confirmed) {
      if (confirmed == true) {
        ref.read(playgroundProgramsProvider.notifier).delete(program.id);
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            backgroundColor: _kSurface,
            content: Text('Deleted "${program.title}".'),
            duration: const Duration(seconds: 2),
          ),
        );
      }
    });
  }

  String _formatDate(DateTime dt) {
    final now = DateTime.now();
    final diff = now.difference(dt);
    if (diff.inMinutes < 1) return 'Just now';
    if (diff.inMinutes < 60) return '${diff.inMinutes}m ago';
    if (diff.inHours < 24) return '${diff.inHours}h ago';
    if (diff.inDays < 7) return '${diff.inDays}d ago';
    return DateFormat('MMM d, yyyy').format(dt);
  }

  @override
  Widget build(BuildContext context) {
    // If a program is active in the editor, render the interactive editor view
    if (_activeProgram != null) {
      return Theme(
        data: ThemeData.dark().copyWith(
          scaffoldBackgroundColor: _kNavy,
          canvasColor: _kSurface,
          inputDecorationTheme: const InputDecorationTheme(
            filled: false,
            fillColor: Colors.transparent,
            border: InputBorder.none,
            enabledBorder: InputBorder.none,
            focusedBorder: InputBorder.none,
          ),
        ),
        child: Scaffold(
          backgroundColor: _kNavy,
          body: SafeArea(
            child: PlaygroundEditorView(
              initialProgram: _activeProgram!,
              onBack: () => setState(() => _activeProgram = null),
            ),
          ),
        ),
      );
    }

    // Otherwise render the Playground Hub
    final programsAsync = ref.watch(playgroundProgramsProvider);

    return CommonHeaderScaffold(
      subtitle: 'Playground • Online Compiler',
      body: programsAsync.when(
        loading: () => const Center(
          child: CircularProgressIndicator(color: _kCyan),
        ),
        error: (err, _) => Center(
          child: Text(
            'Failed to load programs: $err',
            style: const TextStyle(color: Colors.white70),
          ),
        ),
        data: (allPrograms) {
          final filteredPrograms = allPrograms.where((p) {
            final matchesFilter = _selectedFilter == 'ALL' ||
                p.language.toUpperCase() == _selectedFilter;
            final matchesSearch = _searchQuery.isEmpty ||
                p.title.toLowerCase().contains(_searchQuery.toLowerCase()) ||
                p.code.toLowerCase().contains(_searchQuery.toLowerCase());
            return matchesFilter && matchesSearch;
          }).toList();

          return AdaptiveContentContainer(
            maxWidth: 1200,
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 20),
            child: ListView(
              children: [
                _buildHeroBanner(),
                const SizedBox(height: 20),
                _buildFilterAndSearchRow(allPrograms.length),
                const SizedBox(height: 20),
                _buildProgramsGrid(filteredPrograms),
                const SizedBox(height: 60),
              ],
            ),
          );
        },
      ),
    );
  }

  Widget _buildHeroBanner() {
    return Container(
      padding: const EdgeInsets.all(22),
      decoration: BoxDecoration(
        gradient: LinearGradient(
          colors: [
            _kSurface,
            const Color(0xFF0F367A),
            _kNavy,
          ],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: _kCyan.withValues(alpha: 0.35)),
        boxShadow: [
          BoxShadow(
            color: _kCyan.withValues(alpha: 0.1),
            blurRadius: 20,
            offset: const Offset(0, 8),
          ),
        ],
      ),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              gradient: const LinearGradient(
                colors: [_kCyan, _kPurple],
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
              ),
              borderRadius: BorderRadius.circular(16),
            ),
            child: const Icon(Icons.terminal_rounded,
                size: 36, color: Color(0xFF071D43)),
          ),
          const SizedBox(width: 18),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    const Text(
                      'Coding Playground',
                      style: TextStyle(
                        color: Colors.white,
                        fontSize: 22,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    const SizedBox(width: 10),
                    Container(
                      padding: const EdgeInsets.symmetric(
                          horizontal: 8, vertical: 3),
                      decoration: BoxDecoration(
                        color: _kCyan.withValues(alpha: 0.2),
                        borderRadius: BorderRadius.circular(6),
                        border: Border.all(color: _kCyan),
                      ),
                      child: const Text(
                        'REALTIME IDE',
                        style: TextStyle(
                          color: _kCyan,
                          fontSize: 10.5,
                          fontWeight: FontWeight.bold,
                          letterSpacing: 1,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                const Text(
                  'Write, execute, and test Java & Python code with custom input data. Save your programs and pick up right where you left off.',
                  style: TextStyle(color: Colors.white70, fontSize: 13.5),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildFilterAndSearchRow(int totalCount) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final isNarrow = constraints.maxWidth < 650;

        final searchBar = TextField(
          style: const TextStyle(color: Colors.white, fontSize: 13.5),
          decoration: InputDecoration(
            hintText: 'Search programs...',
            hintStyle: const TextStyle(color: Colors.white38),
            prefixIcon: const Icon(Icons.search_rounded,
                color: Colors.white54, size: 20),
            suffixIcon: _searchQuery.isNotEmpty
                ? IconButton(
                    icon: const Icon(Icons.clear_rounded,
                        color: Colors.white54, size: 18),
                    onPressed: () => setState(() => _searchQuery = ''),
                  )
                : null,
            filled: true,
            fillColor: _kSurface,
            contentPadding:
                const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
              borderSide: const BorderSide(color: _kBorder),
            ),
            enabledBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
              borderSide: const BorderSide(color: _kBorder),
            ),
            focusedBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
              borderSide: const BorderSide(color: _kCyan, width: 1.5),
            ),
          ),
          onChanged: (val) => setState(() => _searchQuery = val.trim()),
        );

        final filterChips = Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            _filterChip('ALL', 'All ($totalCount)'),
            const SizedBox(width: 8),
            _filterChip('JAVA', '☕ Java'),
            const SizedBox(width: 8),
            _filterChip('PYTHON', '🐍 Python'),
          ],
        );

        if (isNarrow) {
          return Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              searchBar,
              const SizedBox(height: 12),
              SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: filterChips,
              ),
            ],
          );
        }

        return Row(
          children: [
            Expanded(child: searchBar),
            const SizedBox(width: 16),
            filterChips,
          ],
        );
      },
    );
  }

  Widget _filterChip(String filterKey, String label) {
    final active = _selectedFilter == filterKey;
    return InkWell(
      borderRadius: BorderRadius.circular(10),
      onTap: () => setState(() => _selectedFilter = filterKey),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        decoration: BoxDecoration(
          color: active ? _kCyan : _kSurface,
          borderRadius: BorderRadius.circular(10),
          border: Border.all(color: active ? _kCyan : _kBorder),
        ),
        child: Text(
          label,
          style: TextStyle(
            color: active ? _kNavy : Colors.white70,
            fontSize: 13,
            fontWeight: active ? FontWeight.bold : FontWeight.w600,
          ),
        ),
      ),
    );
  }

  Widget _buildProgramsGrid(List<PlaygroundProgramModel> programs) {
    return LayoutBuilder(
      builder: (context, constraints) {
        int crossAxisCount = 1;
        if (constraints.maxWidth >= 1050) {
          crossAxisCount = 3;
        } else if (constraints.maxWidth >= 650) {
          crossAxisCount = 2;
        }

        final double spacing = 16.0;

        // Total items = 1 (the "+ New Program" card) + programs.length
        final totalCards = 1 + programs.length;

        return GridView.builder(
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
            crossAxisCount: crossAxisCount,
            crossAxisSpacing: spacing,
            mainAxisSpacing: spacing,
            mainAxisExtent: 220,
          ),
          itemCount: totalCards,
          itemBuilder: (context, index) {
            if (index == 0) {
              return _buildNewProgramCard();
            }
            final program = programs[index - 1];
            return _buildSavedProgramCard(program);
          },
        );
      },
    );
  }

  Widget _buildNewProgramCard() {
    return InkWell(
      borderRadius: BorderRadius.circular(18),
      onTap: _openNewProgram,
      child: Container(
        padding: const EdgeInsets.all(20),
        decoration: BoxDecoration(
          gradient: LinearGradient(
            colors: [
              _kSurface.withValues(alpha: 0.9),
              const Color(0xFF0A2252),
            ],
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
          ),
          borderRadius: BorderRadius.circular(18),
          border: Border.all(
            color: _kCyan.withValues(alpha: 0.6),
            width: 1.8,
          ),
          boxShadow: [
            BoxShadow(
              color: _kCyan.withValues(alpha: 0.08),
              blurRadius: 15,
              offset: const Offset(0, 4),
            ),
          ],
        ),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Container(
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: _kCyan.withValues(alpha: 0.15),
                shape: BoxShape.circle,
                border: Border.all(color: _kCyan, width: 1.5),
              ),
              child: const Icon(Icons.add_rounded, color: _kCyan, size: 30),
            ),
            const SizedBox(height: 14),
            const Text(
              'New Program',
              style: TextStyle(
                color: Colors.white,
                fontSize: 17,
                fontWeight: FontWeight.bold,
              ),
            ),
            const SizedBox(height: 6),
            const Text(
              'Open a blank compiler sandbox in Java or Python',
              textAlign: TextAlign.center,
              style: TextStyle(color: Colors.white60, fontSize: 12),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildSavedProgramCard(PlaygroundProgramModel program) {
    final isJava = program.language == 'JAVA';
    final langColor = isJava ? const Color(0xFFF97316) : const Color(0xFF10B981);
    final langLabel = isJava ? '☕ Java' : '🐍 Python';

    // Extract first 2-3 code preview lines
    final codePreview = program.code
        .split('\n')
        .where((line) => line.trim().isNotEmpty && !line.trim().startsWith('//'))
        .take(3)
        .join('\n');

    return InkWell(
      borderRadius: BorderRadius.circular(18),
      onTap: () => _openSavedProgram(program),
      child: Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: _kSurface,
          borderRadius: BorderRadius.circular(18),
          border: Border.all(color: _kBorder),
          boxShadow: [
            BoxShadow(
              color: Colors.black.withValues(alpha: 0.2),
              blurRadius: 10,
              offset: const Offset(0, 4),
            ),
          ],
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // Top Row: Language badge + title + Delete button
            Row(
              children: [
                Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                  decoration: BoxDecoration(
                    color: langColor.withValues(alpha: 0.15),
                    borderRadius: BorderRadius.circular(6),
                    border: Border.all(color: langColor.withValues(alpha: 0.5)),
                  ),
                  child: Text(
                    langLabel,
                    style: TextStyle(
                      color: langColor,
                      fontSize: 11,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                ),
                const Spacer(),
                Text(
                  _formatDate(program.updatedAt),
                  style: TextStyle(
                    color: Colors.white.withValues(alpha: 0.45),
                    fontSize: 11,
                  ),
                ),
                const SizedBox(width: 4),
                IconButton(
                  icon: Icon(Icons.delete_outline_rounded,
                      color: Colors.white.withValues(alpha: 0.4), size: 18),
                  padding: EdgeInsets.zero,
                  constraints: const BoxConstraints(),
                  splashRadius: 16,
                  onPressed: () => _deleteProgram(program),
                  tooltip: 'Delete program',
                ),
              ],
            ),
            const SizedBox(height: 8),

            // Title
            Text(
              program.title,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(
                color: Colors.white,
                fontSize: 15.5,
                fontWeight: FontWeight.bold,
              ),
            ),
            const SizedBox(height: 8),

            // Code Preview Box
            Expanded(
              child: Container(
                width: double.infinity,
                padding: const EdgeInsets.all(8),
                decoration: BoxDecoration(
                  color: const Color(0xFF040D1E),
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: _kBorder.withValues(alpha: 0.5)),
                ),
                child: Text(
                  codePreview.isNotEmpty ? codePreview : '// Empty program',
                  maxLines: 3,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    color: Color(0xFF94A3B8),
                    fontFamily: 'monospace',
                    fontSize: 11,
                    height: 1.35,
                  ),
                ),
              ),
            ),
            const SizedBox(height: 10),

            // Footer: Open Studio link
            Row(
              children: [
                if (program.customInput.isNotEmpty) ...[
                  Icon(Icons.input_rounded,
                      size: 13, color: Colors.white.withValues(alpha: 0.5)),
                  const SizedBox(width: 4),
                  Text(
                    'stdin',
                    style: TextStyle(
                      color: Colors.white.withValues(alpha: 0.5),
                      fontSize: 11,
                      fontFamily: 'monospace',
                    ),
                  ),
                ],
                const Spacer(),
                const Text(
                  'Open Editor',
                  style: TextStyle(
                    color: _kCyan,
                    fontSize: 12.5,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(width: 4),
                const Icon(Icons.arrow_forward_rounded,
                    color: _kCyan, size: 14),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
