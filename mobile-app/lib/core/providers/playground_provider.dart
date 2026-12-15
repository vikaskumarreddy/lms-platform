import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../data/models/playground_program_model.dart';
import '../services/playground_storage_service.dart';
import 'auth_provider.dart';

class PlaygroundNotifier
    extends StateNotifier<AsyncValue<List<PlaygroundProgramModel>>> {
  final Ref ref;

  PlaygroundNotifier(this.ref) : super(const AsyncValue.loading()) {
    load();
  }

  int? get _userId => ref.read(mobileAuthProvider).user?.id;

  Future<void> load() async {
    state = const AsyncValue.loading();
    try {
      final items = await PlaygroundStorageService.loadPrograms(_userId);
      state = AsyncValue.data(items);
    } catch (e, st) {
      state = AsyncValue.error(e, st);
    }
  }

  Future<PlaygroundProgramModel> save(PlaygroundProgramModel program) async {
    final updatedList =
        await PlaygroundStorageService.saveProgram(program, _userId);
    state = AsyncValue.data(updatedList);
    return updatedList.firstWhere((p) => p.id == program.id,
        orElse: () => program);
  }

  Future<void> delete(String programId) async {
    final updatedList =
        await PlaygroundStorageService.deleteProgram(programId, _userId);
    state = AsyncValue.data(updatedList);
  }
}

final playgroundProgramsProvider = StateNotifierProvider<PlaygroundNotifier,
    AsyncValue<List<PlaygroundProgramModel>>>((ref) {
  return PlaygroundNotifier(ref);
});

/// Holds the currently selected program to edit, or null if creating a fresh program.
final activePlaygroundProgramProvider =
    StateProvider<PlaygroundProgramModel?>((ref) => null);
