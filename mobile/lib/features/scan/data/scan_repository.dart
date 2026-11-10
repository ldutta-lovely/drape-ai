import 'dart:typed_data';

import '../../../core/network/api_client.dart';
import '../domain/scan_entities.dart';

abstract class ScanRepository {
  Future<ScanModel> startScan({
    required Uint8List primaryBytes,
    Uint8List? macroBytes,
    Uint8List? labelBytes,
    String? occasion,
    String? season,
    String? notes,
  });

  Future<ScanModel> getScan(String scanId);
  Stream<ScanModel> watchScan(String scanId);
  Future<void> sendFeedback({required String outfitId, required String action});
}

class HttpScanRepository implements ScanRepository {
  final DrapeApiClient _api;

  HttpScanRepository(this._api);

  @override
  Future<ScanModel> startScan({
    required Uint8List primaryBytes,
    Uint8List? macroBytes,
    Uint8List? labelBytes,
    String? occasion,
    String? season,
    String? notes,
  }) async {
    final json = await _api.uploadScan(
      primaryBytes: primaryBytes,
      macroBytes: macroBytes,
      labelBytes: labelBytes,
      occasion: occasion,
      season: season,
      notes: notes,
    );
    return ScanModel.fromJson(json);
  }

  @override
  Future<ScanModel> getScan(String scanId) async {
    final json = await _api.getScan(scanId);
    return ScanModel.fromJson(json);
  }

  @override
  Stream<ScanModel> watchScan(String scanId) async* {
    try {
      await for (final event in _api.streamScanEvents(scanId)) {
        final model = ScanModel.fromJson(event);
        yield model;
        if (model.status == 'completed' || model.status == 'failed') {
          return;
        }
      }
    } catch (_) {
      // Fallback polling if SSE drops
      for (var i = 0; i < 40; i++) {
        await Future<void>.delayed(const Duration(milliseconds: 500));
        final model = await getScan(scanId);
        yield model;
        if (model.status == 'completed' || model.status == 'failed') {
          return;
        }
      }
    }
  }

  @override
  Future<void> sendFeedback({required String outfitId, required String action}) async {
    await _api.submitOutfitFeedback(outfitId: outfitId, action: action);
  }
}
