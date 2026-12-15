import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:lms_student_app/core/providers/data_providers.dart';
import 'package:lms_student_app/core/providers/playground_provider.dart';
import 'package:lms_student_app/core/responsive/responsive_breakpoints.dart';
import 'package:lms_student_app/data/models/playground_program_model.dart';

class PlaygroundEditorView extends ConsumerStatefulWidget {
  final PlaygroundProgramModel initialProgram;
  final VoidCallback onBack;

  const PlaygroundEditorView({
    super.key,
    required this.initialProgram,
    required this.onBack,
  });

  @override
  ConsumerState<PlaygroundEditorView> createState() =>
      _PlaygroundEditorViewState();
}

class _PlaygroundEditorViewState extends ConsumerState<PlaygroundEditorView> {
  late String _programId;
  late String _language;
  late TextEditingController _titleController;
  late TextEditingController _codeController;
  late TextEditingController _inputController;
  late final FocusNode _editorFocusNode;
  late final FocusNode _inputFocusNode;

  String _output = '';
  String? _verdict;
  int? _executionTimeMs;
  bool _isRunning = false;
  bool _isSaving = false;
  bool _hasUnsavedChanges = false;

  // On Mobile: 0 = Code, 1 = Input (stdin), 2 = Output (stdout)
  int _activeMobileTab = 0;

  // On Desktop/Tablet: 0 = Input (stdin), 1 = Output (stdout)
  int _activeConsoleTab = 0;

  static const _kNavy = Color(0xFF071D43);
  static const _kSurface = Color(0xFF0C2B64);
  static const _kBorder = Color(0xFF1E4E8C);
  static const _kEditorBg = Color(0xFF040D1E);
  static const _kCyan = Color(0xFF27D9D3);
  static const _kGreen = Color(0xFF10B981);
  static const _kRed = Color(0xFFEF4444);
  static const _kAmber = Color(0xFFF59E0B);

  @override
  void initState() {
    super.initState();
    _programId = widget.initialProgram.id;
    _language = widget.initialProgram.language;
    _titleController =
        TextEditingController(text: widget.initialProgram.title);
    _codeController = TextEditingController(
        text: widget.initialProgram.code.isNotEmpty
            ? widget.initialProgram.code
            : (_language == 'JAVA'
                ? PlaygroundProgramModel.defaultJavaTemplate
                : PlaygroundProgramModel.defaultPythonTemplate));
    _inputController =
        TextEditingController(text: widget.initialProgram.customInput);
    _output = widget.initialProgram.lastOutput ?? '';
    _verdict = widget.initialProgram.lastVerdict;

    _editorFocusNode = FocusNode(
      debugLabel: 'CodeEditorFocusNode',
      onKeyEvent: _handleEditorKeyEvent,
    );
    _inputFocusNode = FocusNode(
      debugLabel: 'InputStdinFocusNode',
      onKeyEvent: _handleInputKeyEvent,
    );

    _codeController.addListener(_onCodeChanged);
    _inputController.addListener(_onCodeChanged);
  }

  void _onCodeChanged() {
    if (!_hasUnsavedChanges) {
      setState(() => _hasUnsavedChanges = true);
    }
  }

  @override
  void dispose() {
    _codeController.removeListener(_onCodeChanged);
    _inputController.removeListener(_onCodeChanged);
    _editorFocusNode.dispose();
    _inputFocusNode.dispose();
    _titleController.dispose();
    _codeController.dispose();
    _inputController.dispose();
    super.dispose();
  }

  void _onLanguageChanged(String newLang) {
    if (newLang == _language) return;

    final currentIsDefault = _codeController.text.trim() ==
            PlaygroundProgramModel.defaultJavaTemplate.trim() ||
        _codeController.text.trim() ==
            PlaygroundProgramModel.defaultPythonTemplate.trim() ||
        _codeController.text.trim().isEmpty;

    if (currentIsDefault) {
      setState(() {
        _language = newLang;
        _codeController.text = newLang == 'JAVA'
            ? PlaygroundProgramModel.defaultJavaTemplate
            : PlaygroundProgramModel.defaultPythonTemplate;
        _hasUnsavedChanges = true;
      });
      return;
    }

    showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: _kSurface,
        shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(16),
            side: const BorderSide(color: _kBorder)),
        title: const Text('Switch Language?',
            style: TextStyle(color: Colors.white, fontWeight: FontWeight.bold)),
        content: Text(
          'Switching to $newLang will replace current editor code with the starter template. Do you want to proceed?',
          style: const TextStyle(color: Colors.white70),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel', style: TextStyle(color: Colors.white54)),
          ),
          ElevatedButton(
            style: ElevatedButton.styleFrom(
                backgroundColor: _kCyan, foregroundColor: _kNavy),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Switch',
                style: TextStyle(fontWeight: FontWeight.bold)),
          ),
        ],
      ),
    ).then((confirmed) {
      if (confirmed == true) {
        setState(() {
          _language = newLang;
          _codeController.text = newLang == 'JAVA'
              ? PlaygroundProgramModel.defaultJavaTemplate
              : PlaygroundProgramModel.defaultPythonTemplate;
          _hasUnsavedChanges = true;
        });
      }
    });
  }

  void _resetCode() {
    showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: _kSurface,
        shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(16),
            side: const BorderSide(color: _kBorder)),
        title: const Text('Reset Code?',
            style: TextStyle(color: Colors.white, fontWeight: FontWeight.bold)),
        content: Text(
          'This will reset your code back to the default $_language boilerplate template.',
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
            child: const Text('Reset',
                style: TextStyle(fontWeight: FontWeight.bold)),
          ),
        ],
      ),
    ).then((confirmed) {
      if (confirmed == true) {
        setState(() {
          _codeController.text = _language == 'JAVA'
              ? PlaygroundProgramModel.defaultJavaTemplate
              : PlaygroundProgramModel.defaultPythonTemplate;
          _hasUnsavedChanges = true;
        });
      }
    });
  }

  Future<void> _renameProgram() async {
    final tempController = TextEditingController(text: _titleController.text);
    final newName = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: _kSurface,
        shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(16),
            side: const BorderSide(color: _kBorder)),
        title: const Text('Rename Program',
            style: TextStyle(color: Colors.white, fontWeight: FontWeight.bold)),
        content: TextField(
          controller: tempController,
          autofocus: true,
          style: const TextStyle(color: Colors.white),
          decoration: InputDecoration(
            hintText: 'Program name (e.g. Binary Search)',
            hintStyle: const TextStyle(color: Colors.white38),
            filled: true,
            fillColor: _kEditorBg,
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(10),
              borderSide: const BorderSide(color: _kBorder),
            ),
            focusedBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(10),
              borderSide: const BorderSide(color: _kCyan, width: 1.5),
            ),
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Cancel', style: TextStyle(color: Colors.white54)),
          ),
          ElevatedButton(
            style: ElevatedButton.styleFrom(
                backgroundColor: _kCyan, foregroundColor: _kNavy),
            onPressed: () => Navigator.pop(ctx, tempController.text.trim()),
            child: const Text('Save',
                style: TextStyle(fontWeight: FontWeight.bold)),
          ),
        ],
      ),
    );

    if (newName != null && newName.isNotEmpty) {
      setState(() {
        _titleController.text = newName;
        _hasUnsavedChanges = true;
      });
      _saveProgram(showToast: true);
    }
  }

  Future<void> _saveProgram({bool showToast = true}) async {
    setState(() => _isSaving = true);
    try {
      final program = PlaygroundProgramModel(
        id: _programId,
        title: _titleController.text.trim().isNotEmpty
            ? _titleController.text.trim()
            : 'Untitled Program',
        language: _language,
        code: _codeController.text,
        customInput: _inputController.text,
        lastOutput: _output,
        lastVerdict: _verdict,
        createdAt: widget.initialProgram.createdAt,
        updatedAt: DateTime.now(),
      );

      final saved =
          await ref.read(playgroundProgramsProvider.notifier).save(program);
      setState(() {
        _programId = saved.id;
        _hasUnsavedChanges = false;
        _isSaving = false;
      });

      if (showToast && mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            backgroundColor: _kSurface,
            behavior: SnackBarBehavior.floating,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(12),
              side: const BorderSide(color: _kGreen),
            ),
            content: Row(
              children: [
                const Icon(Icons.check_circle_rounded,
                    color: _kGreen, size: 20),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    'Program "${saved.title}" saved successfully!',
                    style: const TextStyle(
                        color: Colors.white, fontWeight: FontWeight.w600),
                  ),
                ),
              ],
            ),
            duration: const Duration(seconds: 2),
          ),
        );
      }
    } catch (e) {
      setState(() => _isSaving = false);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            backgroundColor: _kRed,
            content: Text('Failed to save program: $e'),
          ),
        );
      }
    }
  }

  Future<void> _runCode() async {
    final code = _codeController.text;
    if (code.trim().isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          backgroundColor: _kAmber,
          content: Text('Please write some code before executing.'),
        ),
      );
      return;
    }

    setState(() {
      _isRunning = true;
      _output = 'Compiling and executing ${_language.toLowerCase()} code...\n';
      _verdict = 'RUNNING';
      _executionTimeMs = null;
    });

    // Auto-switch to output pane
    if (context.isMobile) {
      setState(() => _activeMobileTab = 2);
    } else {
      setState(() => _activeConsoleTab = 1);
    }

    try {
      final api = ref.read(apiServiceProvider);
      final res = await api.runCode(
        language: _language,
        code: code,
        customInput: _inputController.text,
      );

      if (!mounted) return;

      final verdict = (res['verdict'] as String?) ??
          (res['overallStatus'] as String?) ??
          'SUCCESS';
      final totalTime = (res['totalExecutionTimeMs'] as num?)?.toInt();
      final compError = res['compilationError'] as String?;
      final rawError = res['error'] as String?;

      String outputText = '';
      final results = res['results'] as List?;
      if (results != null && results.isNotEmpty) {
        final first = Map<String, dynamic>.from(results.first as Map);
        final actual = first['actualOutput'] as String? ?? '';
        final err = (first['error'] as String?) ??
            (first['errorOutput'] as String?);
        outputText = actual;
        if (err != null && err.trim().isNotEmpty) {
          outputText = outputText.isNotEmpty ? '$outputText\n$err' : err;
        }
      }

      if (outputText.isEmpty) {
        if (compError != null && compError.isNotEmpty) {
          outputText = compError;
        } else if (rawError != null && rawError.isNotEmpty) {
          outputText = rawError;
        } else if (verdict == 'SUCCESS') {
          outputText = '(Code executed successfully with no output)';
        } else {
          outputText = 'Execution finished with verdict: $verdict';
        }
      }

      setState(() {
        _output = outputText;
        _verdict = verdict;
        _executionTimeMs = totalTime;
        _isRunning = false;
        _hasUnsavedChanges = true;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _output = 'Error executing code: $e';
        _verdict = 'SYSTEM_ERROR';
        _isRunning = false;
      });
    }
  }

  KeyEventResult _handleEditorKeyEvent(FocusNode node, KeyEvent event) {
    if (event is! KeyDownEvent) return KeyEventResult.ignored;

    // 1. Tab / Shift+Tab -> Indent / Un-indent (Prevents browser button navigation!)
    if (event.logicalKey == LogicalKeyboardKey.tab) {
      if (HardwareKeyboard.instance.isShiftPressed) {
        _unindentSelection();
      } else {
        _indentSelection();
      }
      return KeyEventResult.handled;
    }

    // 2. Ctrl+/ or Cmd+/ -> Toggle Comment
    if ((HardwareKeyboard.instance.isControlPressed ||
            HardwareKeyboard.instance.isMetaPressed) &&
        event.logicalKey == LogicalKeyboardKey.slash) {
      _toggleComment();
      return KeyEventResult.handled;
    }

    // 3. Enter -> Smart Indent
    if (event.logicalKey == LogicalKeyboardKey.enter &&
        !HardwareKeyboard.instance.isControlPressed &&
        !HardwareKeyboard.instance.isMetaPressed) {
      _handleSmartEnter();
      return KeyEventResult.handled;
    }

    // 4. Backspace -> Smart Un-indent
    if (event.logicalKey == LogicalKeyboardKey.backspace &&
        !HardwareKeyboard.instance.isControlPressed &&
        !HardwareKeyboard.instance.isMetaPressed) {
      if (_handleSmartBackspace()) {
        return KeyEventResult.handled;
      }
    }

    return KeyEventResult.ignored;
  }

  KeyEventResult _handleInputKeyEvent(FocusNode node, KeyEvent event) {
    if (event is! KeyDownEvent) return KeyEventResult.ignored;

    // In stdin input, handle Tab so it doesn't jump focus out of the input box
    if (event.logicalKey == LogicalKeyboardKey.tab) {
      final text = _inputController.text;
      final sel = _inputController.selection;
      final start = sel.start >= 0 ? sel.start : text.length;
      final end = sel.end >= 0 ? sel.end : start;
      const tabStr = '    ';
      final newText = text.replaceRange(start, end, tabStr);
      _inputController.value = TextEditingValue(
        text: newText,
        selection: TextSelection.collapsed(offset: start + tabStr.length),
      );
      return KeyEventResult.handled;
    }

    return KeyEventResult.ignored;
  }

  void _indentSelection() {
    final text = _codeController.text;
    final sel = _codeController.selection;
    const tabSpaces = '    ';

    if (!sel.isValid || sel.isCollapsed) {
      // Single cursor: insert 4 spaces at cursor
      final start = sel.start >= 0 ? sel.start : text.length;
      final newText = text.replaceRange(start, start, tabSpaces);
      _codeController.value = TextEditingValue(
        text: newText,
        selection: TextSelection.collapsed(offset: start + tabSpaces.length),
      );
      return;
    }

    // Range selection: indent all selected lines
    final selStart = sel.start < sel.end ? sel.start : sel.end;
    final selEnd = sel.start < sel.end ? sel.end : sel.start;

    final blockStart =
        text.lastIndexOf('\n', selStart > 0 ? selStart - 1 : 0) + 1;
    final nextNewline = text.indexOf('\n', selEnd);
    final blockEnd = nextNewline == -1 ? text.length : nextNewline;

    final block = text.substring(blockStart, blockEnd);
    final lines = block.split('\n');
    final indentedLines = lines.map((line) => '$tabSpaces$line').join('\n');

    final newText = text.replaceRange(blockStart, blockEnd, indentedLines);
    const addedCharsPerLine = tabSpaces.length;
    final totalAddedChars = lines.length * addedCharsPerLine;

    _codeController.value = TextEditingValue(
      text: newText,
      selection: TextSelection(
        baseOffset: selStart + addedCharsPerLine,
        extentOffset: selEnd + totalAddedChars,
      ),
    );
  }

  void _unindentSelection() {
    final text = _codeController.text;
    final sel = _codeController.selection;

    if (!sel.isValid) return;

    final isCollapsed = sel.isCollapsed;
    final selStart = sel.start < sel.end ? sel.start : sel.end;
    final selEnd = sel.start < sel.end ? sel.end : sel.start;

    final blockStart =
        text.lastIndexOf('\n', selStart > 0 ? selStart - 1 : 0) + 1;
    final nextNewline = text.indexOf('\n', selEnd);
    final blockEnd = nextNewline == -1 ? text.length : nextNewline;

    final block = text.substring(blockStart, blockEnd);
    final lines = block.split('\n');
    int removedFirstLine = 0;
    int totalRemoved = 0;

    final unindentedLines = <String>[];
    for (int i = 0; i < lines.length; i++) {
      final line = lines[i];
      int spacesToRemove = 0;
      if (line.startsWith('    ')) {
        spacesToRemove = 4;
      } else if (line.startsWith('\t')) {
        spacesToRemove = 1;
      } else {
        while (spacesToRemove < 4 &&
            spacesToRemove < line.length &&
            line[spacesToRemove] == ' ') {
          spacesToRemove++;
        }
      }

      if (i == 0) removedFirstLine = spacesToRemove;
      totalRemoved += spacesToRemove;

      unindentedLines.add(line.substring(spacesToRemove));
    }

    final newBlock = unindentedLines.join('\n');
    final newText = text.replaceRange(blockStart, blockEnd, newBlock);

    if (isCollapsed) {
      final newPos =
          (selStart - removedFirstLine).clamp(blockStart, newText.length);
      _codeController.value = TextEditingValue(
        text: newText,
        selection: TextSelection.collapsed(offset: newPos),
      );
    } else {
      final newBase =
          (selStart - removedFirstLine).clamp(blockStart, newText.length);
      final newExtent =
          (selEnd - totalRemoved).clamp(newBase, newText.length);
      _codeController.value = TextEditingValue(
        text: newText,
        selection: TextSelection(
          baseOffset: newBase,
          extentOffset: newExtent,
        ),
      );
    }
  }

  void _handleSmartEnter() {
    final text = _codeController.text;
    final sel = _codeController.selection;
    final start = sel.start >= 0 ? sel.start : text.length;
    final end = sel.end >= 0 ? sel.end : start;

    final lineStart = text.lastIndexOf('\n', start > 0 ? start - 1 : 0) + 1;
    final currentLineBeforeCursor = text.substring(lineStart, start);

    final match = RegExp(r'^[ \t]*').firstMatch(currentLineBeforeCursor);
    var indent = match != null ? match.group(0)! : '';

    final trimmed = currentLineBeforeCursor.trimRight();
    if (trimmed.endsWith(':') ||
        trimmed.endsWith('{') ||
        trimmed.endsWith('(') ||
        trimmed.endsWith('[')) {
      indent += '    ';
    }

    final insertion = '\n$indent';
    final newText = text.replaceRange(start, end, insertion);
    _codeController.value = TextEditingValue(
      text: newText,
      selection: TextSelection.collapsed(offset: start + insertion.length),
    );
  }

  bool _handleSmartBackspace() {
    final text = _codeController.text;
    final sel = _codeController.selection;
    if (!sel.isValid || !sel.isCollapsed || sel.start <= 0) return false;

    final start = sel.start;
    final lineStart = text.lastIndexOf('\n', start > 0 ? start - 1 : 0) + 1;
    final currentLineBeforeCursor = text.substring(lineStart, start);

    if (currentLineBeforeCursor.isNotEmpty &&
        currentLineBeforeCursor.trim().isEmpty) {
      final length = currentLineBeforeCursor.length;
      final remainder = length % 4;
      final spacesToDelete = remainder == 0 ? 4 : remainder;

      final newText = text.replaceRange(start - spacesToDelete, start, '');
      _codeController.value = TextEditingValue(
        text: newText,
        selection: TextSelection.collapsed(offset: start - spacesToDelete),
      );
      return true;
    }

    return false;
  }

  void _toggleComment() {
    final text = _codeController.text;
    final sel = _codeController.selection;
    if (!sel.isValid) return;

    final commentPrefix = _language == 'JAVA' ? '// ' : '# ';
    final selStart = sel.start < sel.end ? sel.start : sel.end;
    final selEnd = sel.start < sel.end ? sel.end : sel.start;

    final blockStart =
        text.lastIndexOf('\n', selStart > 0 ? selStart - 1 : 0) + 1;
    final nextNewline = text.indexOf('\n', selEnd);
    final blockEnd = nextNewline == -1 ? text.length : nextNewline;

    final block = text.substring(blockStart, blockEnd);
    final lines = block.split('\n');

    final allCommented = lines.every((line) {
      final t = line.trimLeft();
      return t.isEmpty || t.startsWith(commentPrefix.trim());
    });

    final modifiedLines = <String>[];
    for (final line in lines) {
      if (allCommented) {
        final idx = line.indexOf(commentPrefix.trim());
        if (idx != -1) {
          final after = line.substring(idx);
          if (after.startsWith(commentPrefix)) {
            modifiedLines.add(line.substring(0, idx) +
                line.substring(idx + commentPrefix.length));
          } else {
            modifiedLines.add(line.substring(0, idx) +
                line.substring(idx + commentPrefix.trim().length));
          }
        } else {
          modifiedLines.add(line);
        }
      } else {
        if (line.trim().isEmpty) {
          modifiedLines.add(line);
        } else {
          final match = RegExp(r'^[ \t]*').firstMatch(line);
          final indent = match != null ? match.group(0)! : '';
          final content = line.substring(indent.length);
          modifiedLines.add('$indent$commentPrefix$content');
        }
      }
    }

    final newBlock = modifiedLines.join('\n');
    final newText = text.replaceRange(blockStart, blockEnd, newBlock);
    _codeController.value = TextEditingValue(
      text: newText,
      selection: TextSelection(
        baseOffset: blockStart,
        extentOffset: blockStart + newBlock.length,
      ),
    );
  }

  void _insertSnippet(String snippet, {int cursorOffsetFromEnd = 0}) {
    final text = _codeController.text;
    final sel = _codeController.selection;
    final start = sel.isValid && sel.start >= 0 ? sel.start : text.length;
    final end = sel.isValid && sel.end >= 0 ? sel.end : start;

    final newText = text.replaceRange(start, end, snippet);
    final newCursor =
        (start + snippet.length - cursorOffsetFromEnd).clamp(0, newText.length);
    _codeController.value = TextEditingValue(
      text: newText,
      selection: TextSelection.collapsed(offset: newCursor),
    );
    _editorFocusNode.requestFocus();
  }

  Widget _buildEditorHelperToolbar() {
    return Container(
      height: 38,
      decoration: BoxDecoration(
        color: const Color(0xFF071B38),
        border:
            Border(bottom: BorderSide(color: _kBorder.withValues(alpha: 0.7))),
      ),
      child: ListView(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
        children: [
          _toolbarActionChip(
            label: 'Tab ⇥',
            tooltip: 'Insert 4-space tab indentation (Tab key)',
            icon: Icons.keyboard_tab_rounded,
            onTap: () {
              _indentSelection();
              _editorFocusNode.requestFocus();
            },
          ),
          const SizedBox(width: 4),
          _toolbarActionChip(
            label: '⇤ Shift+Tab',
            tooltip: 'Un-indent line or selected block (Shift+Tab)',
            onTap: () {
              _unindentSelection();
              _editorFocusNode.requestFocus();
            },
          ),
          const SizedBox(width: 4),
          _toolbarActionChip(
            label: _language == 'JAVA' ? '// Comment' : '# Comment',
            tooltip: 'Toggle comment line (Ctrl+/)',
            icon: Icons.comment_outlined,
            onTap: () {
              _toggleComment();
              _editorFocusNode.requestFocus();
            },
          ),
          const SizedBox(width: 6),
          Container(
            width: 1,
            margin: const EdgeInsets.symmetric(vertical: 4),
            color: _kBorder,
          ),
          const SizedBox(width: 6),
          _snippetChip(':',
              tooltip: 'Colon (required for Python def, if, for, while)'),
          const SizedBox(width: 4),
          _snippetChip('()', cursorOffset: 1, tooltip: 'Parentheses'),
          const SizedBox(width: 4),
          _snippetChip('[]', cursorOffset: 1, tooltip: 'Square brackets'),
          const SizedBox(width: 4),
          _snippetChip('{}', cursorOffset: 1, tooltip: 'Curly braces'),
          const SizedBox(width: 4),
          _snippetChip('""', cursorOffset: 1, tooltip: 'Double quotes'),
          const SizedBox(width: 4),
          _snippetChip("''", cursorOffset: 1, tooltip: 'Single quotes'),
          const SizedBox(width: 4),
          _snippetChip(' = ', tooltip: 'Assignment operator'),
          const SizedBox(width: 4),
          _snippetChip(' == ', tooltip: 'Equality check operator'),
          const SizedBox(width: 4),
          _snippetChip('def ', tooltip: 'Python function definition'),
          const SizedBox(width: 4),
          _snippetChip('return ', tooltip: 'Return statement'),
          const SizedBox(width: 4),
          _snippetChip(_language == 'JAVA' ? 'System.out.println();' : 'print()',
              cursorOffset: _language == 'JAVA' ? 2 : 1,
              tooltip: 'Print to stdout'),
        ],
      ),
    );
  }

  Widget _toolbarActionChip({
    required String label,
    required VoidCallback onTap,
    String? tooltip,
    IconData? icon,
  }) {
    final chip = InkWell(
      borderRadius: BorderRadius.circular(6),
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
        decoration: BoxDecoration(
          color: _kSurface,
          borderRadius: BorderRadius.circular(6),
          border: Border.all(color: _kCyan.withValues(alpha: 0.4)),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (icon != null) ...[
              Icon(icon, size: 13, color: _kCyan),
              const SizedBox(width: 4),
            ],
            Text(
              label,
              style: const TextStyle(
                color: _kCyan,
                fontSize: 11.5,
                fontWeight: FontWeight.w600,
                fontFamily: 'monospace',
              ),
            ),
          ],
        ),
      ),
    );

    if (tooltip != null) {
      return Tooltip(message: tooltip, child: chip);
    }
    return chip;
  }

  Widget _snippetChip(
    String snippet, {
    int cursorOffset = 0,
    String? tooltip,
  }) {
    final chip = InkWell(
      borderRadius: BorderRadius.circular(6),
      onTap: () => _insertSnippet(snippet, cursorOffsetFromEnd: cursorOffset),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 3),
        decoration: BoxDecoration(
          color: Colors.white.withValues(alpha: 0.06),
          borderRadius: BorderRadius.circular(6),
          border: Border.all(color: Colors.white.withValues(alpha: 0.12)),
        ),
        child: Text(
          snippet.trim().isNotEmpty ? snippet.trim() : snippet,
          style: const TextStyle(
            color: Colors.white,
            fontSize: 12,
            fontFamily: 'monospace',
            fontWeight: FontWeight.w500,
          ),
        ),
      ),
    );

    if (tooltip != null) {
      return Tooltip(message: tooltip, child: chip);
    }
    return chip;
  }

  @override
  Widget build(BuildContext context) {
    final isDesktop = !context.isMobile;

    final darkTheme = ThemeData.dark().copyWith(
      scaffoldBackgroundColor: _kNavy,
      canvasColor: _kSurface,
      textSelectionTheme: const TextSelectionThemeData(
        cursorColor: _kCyan,
        selectionColor: Color(0xFF1E3A8A),
        selectionHandleColor: _kCyan,
      ),
      inputDecorationTheme: const InputDecorationTheme(
        filled: false,
        fillColor: Colors.transparent,
        border: InputBorder.none,
        enabledBorder: InputBorder.none,
        focusedBorder: InputBorder.none,
        disabledBorder: InputBorder.none,
        errorBorder: InputBorder.none,
        focusedErrorBorder: InputBorder.none,
        contentPadding: EdgeInsets.zero,
        isDense: true,
      ),
    );

    return Theme(
      data: darkTheme,
      child: Focus(
        autofocus: true,
        onKeyEvent: (node, event) {
          if (event is KeyDownEvent &&
              (HardwareKeyboard.instance.isControlPressed ||
                  HardwareKeyboard.instance.isMetaPressed) &&
              event.logicalKey == LogicalKeyboardKey.enter) {
            _runCode();
            return KeyEventResult.handled;
          }
          if (event is KeyDownEvent &&
              (HardwareKeyboard.instance.isControlPressed ||
                  HardwareKeyboard.instance.isMetaPressed) &&
              event.logicalKey == LogicalKeyboardKey.keyS) {
            _saveProgram(showToast: true);
            return KeyEventResult.handled;
          }
          return KeyEventResult.ignored;
        },
        child: Container(
          color: _kNavy,
          child: Column(
            children: [
              _buildTopToolbar(isDesktop),
              if (!isDesktop) _buildMobileTabBar(),
              Expanded(
                child: isDesktop
                    ? _buildDesktopWorkspace()
                    : _buildMobileWorkspace(),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildTopToolbar(bool isDesktop) {
    return Container(
      padding: EdgeInsets.symmetric(
        horizontal: isDesktop ? 18 : 12,
        vertical: 10,
      ),
      decoration: const BoxDecoration(
        color: _kSurface,
        border: Border(bottom: BorderSide(color: _kBorder)),
      ),
      child: Row(
        children: [
          // Back button
          Tooltip(
            message: 'Back to Playground Hub',
            child: InkWell(
              borderRadius: BorderRadius.circular(8),
              onTap: () {
                if (_hasUnsavedChanges) {
                  showDialog<bool>(
                    context: context,
                    builder: (ctx) => AlertDialog(
                      backgroundColor: _kSurface,
                      shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(16),
                          side: const BorderSide(color: _kBorder)),
                      title: const Text('Unsaved Changes',
                          style: TextStyle(
                              color: Colors.white,
                              fontWeight: FontWeight.bold)),
                      content: const Text(
                        'You have unsaved changes in your program. Do you want to save before leaving?',
                        style: TextStyle(color: Colors.white70),
                      ),
                      actions: [
                        TextButton(
                          onPressed: () {
                            Navigator.pop(ctx, true);
                            widget.onBack();
                          },
                          child: const Text('Discard & Leave',
                              style: TextStyle(color: _kRed)),
                        ),
                        ElevatedButton(
                          style: ElevatedButton.styleFrom(
                              backgroundColor: _kCyan,
                              foregroundColor: _kNavy),
                          onPressed: () async {
                            Navigator.pop(ctx, true);
                            await _saveProgram(showToast: false);
                            widget.onBack();
                          },
                          child: const Text('Save & Leave',
                              style: TextStyle(fontWeight: FontWeight.bold)),
                        ),
                      ],
                    ),
                  );
                } else {
                  widget.onBack();
                }
              },
              child: Container(
                padding: const EdgeInsets.all(8),
                decoration: BoxDecoration(
                  color: Colors.white.withValues(alpha: 0.08),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: const Icon(Icons.arrow_back_rounded,
                    color: Colors.white, size: 20),
              ),
            ),
          ),
          const SizedBox(width: 12),

          // Title & Rename
          Expanded(
            child: InkWell(
              borderRadius: BorderRadius.circular(8),
              onTap: _renameProgram,
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 2),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Flexible(
                      child: Text(
                        _titleController.text,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                          color: Colors.white,
                          fontSize: 16,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                    ),
                    const SizedBox(width: 6),
                    Icon(Icons.edit_rounded,
                        color: Colors.white.withValues(alpha: 0.5), size: 15),
                    if (_hasUnsavedChanges) ...[
                      const SizedBox(width: 6),
                      Container(
                        width: 8,
                        height: 8,
                        decoration: const BoxDecoration(
                          color: _kCyan,
                          shape: BoxShape.circle,
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ),

          // Language Selector
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 2),
            decoration: BoxDecoration(
              color: _kEditorBg,
              borderRadius: BorderRadius.circular(8),
              border: Border.all(color: _kBorder),
            ),
            child: DropdownButtonHideUnderline(
              child: DropdownButton<String>(
                value: _language,
                dropdownColor: _kSurface,
                icon: const Icon(Icons.keyboard_arrow_down_rounded,
                    color: _kCyan, size: 18),
                style: const TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w600,
                    fontSize: 13),
                items: const [
                  DropdownMenuItem(
                    value: 'JAVA',
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text('☕ ', style: TextStyle(fontSize: 14)),
                        Text('Java 21'),
                      ],
                    ),
                  ),
                  DropdownMenuItem(
                    value: 'PYTHON',
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text('🐍 ', style: TextStyle(fontSize: 14)),
                        Text('Python 3'),
                      ],
                    ),
                  ),
                ],
                onChanged: (val) {
                  if (val != null) _onLanguageChanged(val);
                },
              ),
            ),
          ),
          const SizedBox(width: 8),

          // Reset Button
          if (isDesktop) ...[
            Tooltip(
              message: 'Reset to default template',
              child: OutlinedButton.icon(
                style: OutlinedButton.styleFrom(
                  foregroundColor: Colors.white70,
                  side: const BorderSide(color: _kBorder),
                  padding:
                      const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                  shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(8)),
                ),
                icon: const Icon(Icons.refresh_rounded, size: 16),
                label: const Text('Reset', style: TextStyle(fontSize: 13)),
                onPressed: _resetCode,
              ),
            ),
            const SizedBox(width: 8),
          ],

          // Save Button
          ElevatedButton.icon(
            style: ElevatedButton.styleFrom(
              backgroundColor: _kSurface,
              foregroundColor: _hasUnsavedChanges ? _kCyan : Colors.white70,
              side: BorderSide(
                  color: _hasUnsavedChanges ? _kCyan : _kBorder, width: 1.2),
              padding: EdgeInsets.symmetric(
                  horizontal: isDesktop ? 14 : 10, vertical: 10),
              shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(8)),
              elevation: 0,
            ),
            icon: _isSaving
                ? const SizedBox(
                    width: 14,
                    height: 14,
                    child: CircularProgressIndicator(
                        strokeWidth: 2, color: _kCyan),
                  )
                : Icon(Icons.save_rounded,
                    size: 16,
                    color: _hasUnsavedChanges ? _kCyan : Colors.white70),
            label: Text(
              isDesktop ? (_isSaving ? 'Saving...' : 'Save') : '',
              style: const TextStyle(fontSize: 13, fontWeight: FontWeight.bold),
            ),
            onPressed: _isSaving ? null : () => _saveProgram(showToast: true),
          ),
          const SizedBox(width: 8),

          // Run Button
          ElevatedButton.icon(
            style: ElevatedButton.styleFrom(
              backgroundColor: _kCyan,
              foregroundColor: _kNavy,
              padding: EdgeInsets.symmetric(
                  horizontal: isDesktop ? 18 : 12, vertical: 10),
              shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(8)),
              elevation: 4,
              shadowColor: _kCyan.withValues(alpha: 0.4),
            ),
            icon: _isRunning
                ? const SizedBox(
                    width: 16,
                    height: 16,
                    child: CircularProgressIndicator(
                        strokeWidth: 2, color: _kNavy),
                  )
                : const Icon(Icons.play_arrow_rounded, size: 18),
            label: Text(
              _isRunning
                  ? (isDesktop ? 'Running...' : '')
                  : (isDesktop ? 'Run Code' : 'Run'),
              style: const TextStyle(fontSize: 13, fontWeight: FontWeight.bold),
            ),
            onPressed: _isRunning ? null : _runCode,
          ),
        ],
      ),
    );
  }

  Widget _buildMobileTabBar() {
    return Container(
      color: _kSurface,
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      child: Row(
        children: [
          _mobileTabButton(0, 'Code', Icons.code_rounded),
          const SizedBox(width: 8),
          _mobileTabButton(1, 'Input (stdin)', Icons.input_rounded),
          const SizedBox(width: 8),
          _mobileTabButton(2, 'Output', Icons.terminal_rounded,
              badge: _verdict != null),
        ],
      ),
    );
  }

  Widget _mobileTabButton(int index, String label, IconData icon,
      {bool badge = false}) {
    final active = _activeMobileTab == index;
    return Expanded(
      child: InkWell(
        borderRadius: BorderRadius.circular(8),
        onTap: () => setState(() => _activeMobileTab = index),
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: 8),
          decoration: BoxDecoration(
            color: active ? _kCyan.withValues(alpha: 0.15) : Colors.transparent,
            borderRadius: BorderRadius.circular(8),
            border: Border.all(
                color: active ? _kCyan : Colors.white.withValues(alpha: 0.1)),
          ),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(icon, size: 15, color: active ? _kCyan : Colors.white70),
              const SizedBox(width: 6),
              Text(
                label,
                style: TextStyle(
                  color: active ? _kCyan : Colors.white70,
                  fontSize: 12,
                  fontWeight: active ? FontWeight.bold : FontWeight.w500,
                ),
              ),
              if (badge && !active) ...[
                const SizedBox(width: 4),
                Container(
                  width: 6,
                  height: 6,
                  decoration: BoxDecoration(
                    color: _getVerdictColor(),
                    shape: BoxShape.circle,
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildDesktopWorkspace() {
    return Row(
      children: [
        // Left Column: Code Editor
        Expanded(
          flex: 6,
          child: _buildEditorPane(),
        ),

        // Divider
        Container(width: 1, color: _kBorder),

        // Right Column: Input & Output Console
        Expanded(
          flex: 4,
          child: _buildConsolePane(),
        ),
      ],
    );
  }

  Widget _buildMobileWorkspace() {
    switch (_activeMobileTab) {
      case 1:
        return _buildInputPane();
      case 2:
        return _buildOutputPane();
      default:
        return _buildEditorPane();
    }
  }

  Widget _buildEditorPane() {
    final lineCount = '\n'.allMatches(_codeController.text).length + 1;

    return Container(
      color: _kEditorBg,
      child: Column(
        children: [
          // Editor Sub-header
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
            decoration: const BoxDecoration(
              color: _kSurface,
              border: Border(bottom: BorderSide(color: _kBorder)),
            ),
            child: Row(
              children: [
                const Icon(Icons.code_rounded, color: _kCyan, size: 16),
                const SizedBox(width: 8),
                Text(
                  _language == 'JAVA' ? 'Solution.java' : 'solution.py',
                  style: const TextStyle(
                    color: Colors.white,
                    fontFamily: 'monospace',
                    fontSize: 12.5,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const Spacer(),
                Text(
                  '$lineCount lines  •  ${_codeController.text.length} chars',
                  style: TextStyle(
                    color: Colors.white.withValues(alpha: 0.5),
                    fontSize: 11.5,
                    fontFamily: 'monospace',
                  ),
                ),
              ],
            ),
          ),

          // Helper Toolbar with quick indent, comments, and syntax chips
          _buildEditorHelperToolbar(),

          // Code Text Area with Line Numbers
          Expanded(
            child: Container(
              color: const Color(0xFF030816),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  // Line numbers gutter
                  Container(
                    width: 48,
                    padding: const EdgeInsets.only(top: 14, right: 10),
                    color: const Color(0xFF020610),
                    child: ListView.builder(
                      itemCount: lineCount,
                      physics: const NeverScrollableScrollPhysics(),
                      itemBuilder: (context, i) => Text(
                        '${i + 1}',
                        textAlign: TextAlign.right,
                        style: const TextStyle(
                          color: Color(0xFF64748B),
                          fontFamily: 'monospace',
                          fontSize: 13,
                          height: 1.5,
                        ),
                      ),
                    ),
                  ),

                  // Divider
                  Container(
                      width: 1, color: _kBorder.withValues(alpha: 0.5)),

                  // Code Text Input
                  Expanded(
                    child: Container(
                      color: const Color(0xFF030816),
                      padding: const EdgeInsets.fromLTRB(14, 14, 14, 14),
                      child: TextField(
                        focusNode: _editorFocusNode,
                        controller: _codeController,
                        maxLines: null,
                        expands: true,
                        cursorColor: _kCyan,
                        cursorWidth: 2.0,
                        style: const TextStyle(
                          color: Color(0xFFF8FAFC),
                          fontFamily: 'monospace',
                          fontSize: 13.5,
                          height: 1.5,
                          fontWeight: FontWeight.w400,
                        ),
                        decoration: const InputDecoration(
                          filled: false,
                          fillColor: Colors.transparent,
                          border: InputBorder.none,
                          enabledBorder: InputBorder.none,
                          focusedBorder: InputBorder.none,
                          disabledBorder: InputBorder.none,
                          errorBorder: InputBorder.none,
                          focusedErrorBorder: InputBorder.none,
                          contentPadding: EdgeInsets.zero,
                          isDense: true,
                        ),
                        keyboardType: TextInputType.multiline,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildConsolePane() {
    return Container(
      color: _kNavy,
      child: Column(
        children: [
          // Console tab header
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
            decoration: const BoxDecoration(
              color: _kSurface,
              border: Border(bottom: BorderSide(color: _kBorder)),
            ),
            child: Row(
              children: [
                Expanded(
                  child: _consoleTabButton(
                      0, 'Input (stdin)', Icons.input_rounded),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: _consoleTabButton(
                      1, 'Output (stdout)', Icons.terminal_rounded,
                      hasOutput: _output.isNotEmpty),
                ),
              ],
            ),
          ),

          // Console content
          Expanded(
            child:
                _activeConsoleTab == 0 ? _buildInputPane() : _buildOutputPane(),
          ),
        ],
      ),
    );
  }

  Widget _consoleTabButton(int index, String label, IconData icon,
      {bool hasOutput = false}) {
    final active = _activeConsoleTab == index;
    return InkWell(
      borderRadius: BorderRadius.circular(6),
      onTap: () => setState(() => _activeConsoleTab = index),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
        decoration: BoxDecoration(
          color: active ? _kCyan.withValues(alpha: 0.15) : Colors.transparent,
          borderRadius: BorderRadius.circular(6),
          border: Border.all(color: active ? _kCyan : Colors.transparent),
        ),
        child: Row(
          mainAxisAlignment: MainAxisAlignment.center,
          mainAxisSize: MainAxisSize.max,
          children: [
            Icon(icon, size: 14, color: active ? _kCyan : Colors.white70),
            const SizedBox(width: 6),
            Flexible(
              child: Text(
                label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  color: active ? _kCyan : Colors.white70,
                  fontSize: 12,
                  fontWeight: active ? FontWeight.bold : FontWeight.w500,
                ),
              ),
            ),
            if (hasOutput && !active) ...[
              const SizedBox(width: 6),
              Container(
                width: 6,
                height: 6,
                decoration: BoxDecoration(
                  color: _getVerdictColor(),
                  shape: BoxShape.circle,
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _buildInputPane() {
    return Container(
      color: _kEditorBg,
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.input_rounded, color: _kCyan, size: 16),
              const SizedBox(width: 8),
              const Text(
                'Custom Stdin Input',
                style: TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.bold,
                    fontSize: 13),
              ),
              const Spacer(),
              if (_inputController.text.isNotEmpty)
                TextButton.icon(
                  style: TextButton.styleFrom(
                    padding:
                        const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                    minimumSize: Size.zero,
                  ),
                  icon: const Icon(Icons.clear_rounded,
                      size: 14, color: Colors.white54),
                  label: const Text('Clear',
                      style: TextStyle(color: Colors.white54, fontSize: 11.5)),
                  onPressed: () => setState(() => _inputController.clear()),
                ),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            'Pass data directly into standard input (Scanner / sys.stdin).',
            style: TextStyle(
                color: Colors.white.withValues(alpha: 0.5), fontSize: 11.5),
          ),
          const SizedBox(height: 12),
          Expanded(
            child: Container(
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: const Color(0xFF030816),
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: _kBorder),
              ),
              child: TextField(
                focusNode: _inputFocusNode,
                controller: _inputController,
                maxLines: null,
                expands: true,
                cursorColor: _kCyan,
                cursorWidth: 2.0,
                style: const TextStyle(
                  color: Color(0xFFF8FAFC),
                  fontFamily: 'monospace',
                  fontSize: 13,
                  height: 1.45,
                ),
                decoration: const InputDecoration(
                  hintText:
                      'Enter test input values here (e.g. numbers, words, arrays)...',
                  hintStyle: TextStyle(
                    color: Color(0xFF64748B),
                    fontFamily: 'monospace',
                    fontSize: 12.5,
                  ),
                  filled: false,
                  fillColor: Colors.transparent,
                  border: InputBorder.none,
                  enabledBorder: InputBorder.none,
                  focusedBorder: InputBorder.none,
                  disabledBorder: InputBorder.none,
                  errorBorder: InputBorder.none,
                  focusedErrorBorder: InputBorder.none,
                  contentPadding: EdgeInsets.zero,
                  isDense: true,
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildOutputPane() {
    final verdictColor = _getVerdictColor();

    return Container(
      color: _kEditorBg,
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Status bar
          Row(
            children: [
              const Icon(Icons.terminal_rounded, color: _kCyan, size: 16),
              const SizedBox(width: 8),
              const Text(
                'Terminal Output',
                style: TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.bold,
                    fontSize: 13),
              ),
              const Spacer(),
              if (_verdict != null) ...[
                Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                  decoration: BoxDecoration(
                    color: verdictColor.withValues(alpha: 0.15),
                    borderRadius: BorderRadius.circular(6),
                    border: Border.all(color: verdictColor),
                  ),
                  child: Text(
                    _verdict!,
                    style: TextStyle(
                      color: verdictColor,
                      fontSize: 11,
                      fontWeight: FontWeight.bold,
                      letterSpacing: 0.5,
                    ),
                  ),
                ),
                if (_executionTimeMs != null) ...[
                  const SizedBox(width: 8),
                  Text(
                    '${_executionTimeMs}ms',
                    style: TextStyle(
                      color: Colors.white.withValues(alpha: 0.5),
                      fontSize: 11,
                      fontFamily: 'monospace',
                    ),
                  ),
                ],
              ],
            ],
          ),
          const SizedBox(height: 12),

          // Output box
          Expanded(
            child: Container(
              width: double.infinity,
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: const Color(0xFF030816),
                borderRadius: BorderRadius.circular(10),
                border: Border.all(
                  color: _verdict == 'COMPILATION_ERROR' ||
                          _verdict == 'RUNTIME_ERROR'
                      ? _kRed.withValues(alpha: 0.6)
                      : _kBorder,
                ),
              ),
              child: _output.isEmpty
                  ? Center(
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(Icons.play_circle_outline_rounded,
                              size: 40,
                              color: Colors.white.withValues(alpha: 0.2)),
                          const SizedBox(height: 10),
                          Text(
                            'Click "Run Code" (or Ctrl + Enter) to execute.',
                            style: TextStyle(
                              color: Colors.white.withValues(alpha: 0.4),
                              fontSize: 12.5,
                            ),
                          ),
                        ],
                      ),
                    )
                  : SingleChildScrollView(
                      child: SelectableText(
                        _output,
                        style: TextStyle(
                          color: _verdict == 'COMPILATION_ERROR' ||
                                  _verdict == 'RUNTIME_ERROR'
                              ? const Color(0xFFFCA5A5)
                              : const Color(0xFF6EE7B7),
                          fontFamily: 'monospace',
                          fontSize: 12.5,
                          height: 1.45,
                        ),
                      ),
                    ),
            ),
          ),

          // Copy Output Action
          if (_output.isNotEmpty) ...[
            const SizedBox(height: 8),
            Align(
              alignment: Alignment.centerRight,
              child: TextButton.icon(
                style: TextButton.styleFrom(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                  minimumSize: Size.zero,
                ),
                icon: const Icon(Icons.copy_rounded,
                    size: 13, color: Colors.white54),
                label: const Text('Copy Output',
                    style: TextStyle(color: Colors.white54, fontSize: 11)),
                onPressed: () {
                  Clipboard.setData(ClipboardData(text: _output));
                  ScaffoldMessenger.of(context).showSnackBar(
                    const SnackBar(
                      content: Text('Output copied to clipboard!'),
                      duration: Duration(seconds: 1),
                    ),
                  );
                },
              ),
            ),
          ],
        ],
      ),
    );
  }

  Color _getVerdictColor() {
    switch (_verdict) {
      case 'SUCCESS':
      case 'ACCEPTED':
        return _kGreen;
      case 'COMPILATION_ERROR':
      case 'RUNTIME_ERROR':
        return _kRed;
      case 'TIME_LIMIT_EXCEEDED':
        return _kAmber;
      case 'RUNNING':
        return _kCyan;
      default:
        return Colors.white54;
    }
  }
}
