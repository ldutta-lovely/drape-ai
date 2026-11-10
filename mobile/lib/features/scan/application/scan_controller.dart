import 'dart:async';
import 'dart:typed_data';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../onboarding/domain/consent_state.dart';
import '../data/scan_repository.dart';
import '../domain/scan_entities.dart';

class ScanViewState {
  final bool isUploading;
  final bool isDeepRunning;
  final ScanModel? scan;
  final String? error;

  const ScanViewState({
    this.isUploading = false,
    this.isDeepRunning = false,
    this.scan,
    this.error,
  });

  ScanViewState copyWith({
    bool? isUploading,
    bool? isDeepRunning,
    ScanModel? scan,
    String? error,
  }) {
    return ScanViewState(
      isUploading: isUploading ?? this.isUploading,
      isDeepRunning: isDeepRunning ?? this.isDeepRunning,
      scan: scan ?? this.scan,
      error: error,
    );
  }
}

final scanRepositoryProvider = Provider<ScanRepository>((ref) {
  return HttpScanRepository(ref.watch(apiClientProvider));
});

class ScanController extends StateNotifier<ScanViewState> {
  final ScanRepository _repo;
  StreamSubscription<ScanModel>? _sub;

  ScanController(this._repo) : super(const ScanViewState());

  Future<void> runScan({
    required Uint8List primaryBytes,
    Uint8List? macroBytes,
    Uint8List? labelBytes,
    String? occasion,
    String? season,
    String? notes,
  }) async {
    await _sub?.cancel();
    state = const ScanViewState(isUploading: true);
    try {
      final fastModel = await _repo.startScan(
        primaryBytes: primaryBytes,
        macroBytes: macroBytes,
        labelBytes: labelBytes,
        occasion: occasion,
        season: season,
        notes: notes,
      );
      final done = fastModel.status == 'completed' || fastModel.status == 'failed';
      state = ScanViewState(
        isUploading: false,
        isDeepRunning: !done,
        scan: fastModel,
      );

      if (!done) {
        _sub = _repo.watchScan(fastModel.scanId).listen(
          (updated) {
            final finished = updated.status == 'completed' || updated.status == 'failed';
            state = ScanViewState(
              isUploading: false,
              isDeepRunning: !finished,
              scan: updated,
            );
          },
          onError: (Object err) {
            state = state.copyWith(isDeepRunning: false, error: err.toString());
          },
        );
      }
    } catch (e) {
      state = ScanViewState(isUploading: false, isDeepRunning: false, error: e.toString());
    }
  }

  Future<void> reactToOutfit(String outfitId, String action) async {
    await _repo.sendFeedback(outfitId: outfitId, action: action);
  }

  @override
  void dispose() {
    _sub?.cancel();
    super.dispose();
  }
}

final scanControllerProvider = StateNotifierProvider<ScanController, ScanViewState>((ref) {
  return ScanController(ref.watch(scanRepositoryProvider));
});
