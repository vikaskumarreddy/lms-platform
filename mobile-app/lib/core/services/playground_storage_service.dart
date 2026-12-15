import 'dart:convert';
import 'package:shared_preferences/shared_preferences.dart';
import '../../data/models/playground_program_model.dart';

/// Local persistence service for student Playground programs.
class PlaygroundStorageService {
  static const String _baseKey = 'axisora_playground_programs_';

  static String _storageKey(int? userId) => '$_baseKey${userId ?? 0}';

  /// Loads all saved programs for the current user, newest first.
  static Future<List<PlaygroundProgramModel>> loadPrograms(int? userId) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final raw = prefs.getString(_storageKey(userId));
      if (raw == null || raw.trim().isEmpty) {
        return <PlaygroundProgramModel>[];
      }
      final list = jsonDecode(raw) as List;
      final programs = list
          .map((item) =>
              PlaygroundProgramModel.fromJson(Map<String, dynamic>.from(item as Map)))
          .toList();
      programs.sort((a, b) => b.updatedAt.compareTo(a.updatedAt));
      return programs;
    } catch (_) {
      return <PlaygroundProgramModel>[];
    }
  }

  /// Saves or updates a program in local storage.
  static Future<List<PlaygroundProgramModel>> saveProgram(
    PlaygroundProgramModel program,
    int? userId,
  ) async {
    final current = await loadPrograms(userId);
    final index = current.indexWhere((p) => p.id == program.id);

    final updatedProgram = program.copyWith(updatedAt: DateTime.now());

    if (index >= 0) {
      current[index] = updatedProgram;
    } else {
      current.insert(0, updatedProgram);
    }

    current.sort((a, b) => b.updatedAt.compareTo(a.updatedAt));
    await _persist(current, userId);
    return current;
  }

  /// Deletes a program by ID.
  static Future<List<PlaygroundProgramModel>> deleteProgram(
    String programId,
    int? userId,
  ) async {
    final current = await loadPrograms(userId);
    current.removeWhere((p) => p.id == programId);
    await _persist(current, userId);
    return current;
  }

  static Future<void> _persist(
    List<PlaygroundProgramModel> programs,
    int? userId,
  ) async {
    final prefs = await SharedPreferences.getInstance();
    final jsonList = programs.map((p) => p.toJson()).toList();
    await prefs.setString(_storageKey(userId), jsonEncode(jsonList));
  }
}
