import 'dart:async';
import 'dart:typed_data';

import 'package:drapeai_mobile/features/scan/application/scan_controller.dart';
import 'package:drapeai_mobile/features/scan/data/scan_repository.dart';
import 'package:drapeai_mobile/features/scan/domain/scan_entities.dart';
import 'package:flutter_test/flutter_test.dart';

class _FakeScanRepo implements ScanRepository {
  final _streamCtrl = StreamController<ScanModel>();

  @override
  Future<ScanModel> startScan({
    required Uint8List primaryBytes,
    Uint8List? macroBytes,
    Uint8List? labelBytes,
    String? occasion,
    String? season,
    String? notes,
  }) async {
    return const ScanModel(
      scanId: 'scan-1',
      status: 'fast_complete',
      exifStripped: true,
      fastResult: FastScanResult(
        garmentType: 'kurta',
        culturalCategory: 'south_asian',
        colors: [ColorGuess(name: 'Indigo', hex: '#243668', role: 'primary', confidence: 0.9)],
        pattern: 'block_print',
        style: 'artisanal',
        formality: 'smart_casual',
        season: 'summer',
        roughFabric: 'khadi',
        confidence: 0.84,
        isEstimated: true,
        disclaimer: 'Preliminary visual estimate.',
      ),
    );
  }

  @override
  Future<ScanModel> getScan(String scanId) async {
    return const ScanModel(scanId: 'scan-1', status: 'completed', exifStripped: true);
  }

  @override
  Stream<ScanModel> watchScan(String scanId) => _streamCtrl.stream;

  void emitCompleted() {
    _streamCtrl.add(
      const ScanModel(
        scanId: 'scan-1',
        status: 'completed',
        exifStripped: true,
        deepResult: DeepScanResult(
          garmentType: 'kurta',
          primaryFabric: 'khadi',
          fabricConfidence: 0.88,
          ocrFused: false,
          textureNotes: 'Handspun slub texture.',
          fabricDisclaimer: 'Estimated visually — not a lab test.',
          qualityOverallScore: 4.1,
          qualityConfidence: 0.78,
          macroUsed: true,
          qualityCaveats: ['Visually estimated.'],
          qualityMetrics: [],
          careGuidance: {'washing': 'Cold hand wash'},
        ),
      ),
    );
  }

  @override
  Future<void> sendFeedback({required String outfitId, required String action}) async {}
}

void main() {
  test('ScanController transitions from fast_complete to completed via watch stream', () async {
    final repo = _FakeScanRepo();
    final ctrl = ScanController(repo);

    await ctrl.runScan(primaryBytes: Uint8List.fromList([1, 2, 3]));
    expect(ctrl.state.scan?.status, 'fast_complete');
    expect(ctrl.state.isDeepRunning, isTrue);
    expect(ctrl.state.scan?.fastResult?.garmentType, 'kurta');

    repo.emitCompleted();
    await Future<void>.delayed(const Duration(milliseconds: 20));
    expect(ctrl.state.scan?.status, 'completed');
    expect(ctrl.state.isDeepRunning, isFalse);
    expect(ctrl.state.scan?.deepResult?.primaryFabric, 'khadi');
    ctrl.dispose();
  });
}
