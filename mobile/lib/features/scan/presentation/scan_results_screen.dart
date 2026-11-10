import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/widgets/confidence_badge.dart';
import '../../wardrobe/application/wardrobe_controller.dart';
import '../application/scan_controller.dart';
import '../domain/scan_entities.dart';
import 'widgets/outfit_card.dart';

class ScanResultsScreen extends ConsumerWidget {
  const ScanResultsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final state = ref.watch(scanControllerProvider);
    final wardrobeState = ref.watch(wardrobeControllerProvider);
    final scan = state.scan;
    final garmentId = scan?.garmentId;
    final isSaved = garmentId != null && wardrobeState.savedGarmentIds.contains(garmentId);

    return Scaffold(
      appBar: AppBar(title: const Text('Garment Intelligence')),
      body: state.isUploading && scan == null
          ? const Center(child: CircularProgressIndicator())
          : state.error != null && scan == null
              ? Center(child: Padding(padding: const EdgeInsets.all(24), child: Text('Scan failed: ${state.error}')))
              : scan == null
                  ? const Center(child: Text('No scan active.'))
                  : ListView(
                      padding: const EdgeInsets.all(16),
                      children: [
                        if (scan.fastResult != null) _FastSummaryCard(fast: scan.fastResult!, exifStripped: scan.exifStripped),
                        if (garmentId != null) ...[
                          const SizedBox(height: 10),
                          ElevatedButton.icon(
                            icon: Icon(isSaved ? Icons.check : Icons.checkroom),
                            label: Text(isSaved ? 'Saved to Wardrobe' : 'Save to Wardrobe'),
                            onPressed: (isSaved || wardrobeState.isLoading)
                                ? null
                                : () async {
                                    await ref.read(wardrobeControllerProvider.notifier).saveScannedGarment(garmentId);
                                    if (context.mounted) {
                                      ScaffoldMessenger.of(context).showSnackBar(
                                        const SnackBar(content: Text('Added garment to your digital wardrobe')),
                                      );
                                    }
                                  },
                          ),
                        ],
                        if (state.isDeepRunning)
                          const Card(
                            margin: EdgeInsets.only(top: 12),
                            child: Padding(
                              padding: EdgeInsets.all(16),
                              child: Row(
                                children: [
                                  SizedBox(height: 18, width: 18, child: CircularProgressIndicator(strokeWidth: 2)),
                                  SizedBox(width: 12),
                                  Expanded(
                                    child: Text('Running deep fabric, quality & outfit matching in the background...'),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        if (scan.deepResult != null) ...[
                          const SizedBox(height: 12),
                          _FabricAndQualitySection(deep: scan.deepResult!),
                          const SizedBox(height: 12),
                          _CareSection(care: scan.deepResult!.careGuidance),
                        ],
                        if (scan.outfits.isNotEmpty) ...[
                          const SizedBox(height: 16),
                          Text(
                            'Best-Matching Outfits',
                            style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.bold),
                          ),
                          const SizedBox(height: 8),
                          ...scan.outfits.map(
                            (o) => OutfitCard(
                              outfit: o,
                              onFeedback: (action) async {
                                await ref.read(scanControllerProvider.notifier).reactToOutfit(o.id, action);
                                if (context.mounted) {
                                  ScaffoldMessenger.of(context).showSnackBar(
                                    SnackBar(content: Text('Saved "$action" feedback')),
                                  );
                                }
                              },
                            ),
                          ),
                        ],
                      ],
                    ),
    );
  }
}

class _FastSummaryCard extends StatelessWidget {
  final FastScanResult fast;
  final bool exifStripped;

  const _FastSummaryCard({required this.fast, required this.exifStripped});

  @override
  Widget build(BuildContext context) {
    final colorNames = fast.colors.map((c) => c.name).join(', ');
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    fast.garmentType.replaceAll('_', ' ').toUpperCase(),
                    style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.bold),
                  ),
                ),
                ConfidenceBadge(confidence: fast.confidence, isEstimated: fast.isEstimated),
              ],
            ),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 6,
              children: [
                Chip(label: Text('Category: ${fast.culturalCategory.replaceAll('_', ' ')}')),
                Chip(label: Text('Color: $colorNames')),
                Chip(label: Text('Pattern: ${fast.pattern.replaceAll('_', ' ')}')),
                Chip(label: Text('Formality: ${fast.formality.replaceAll('_', ' ')}')),
                Chip(label: Text('Season: ${fast.season.replaceAll('_', ' ')}')),
                if (exifStripped) const Chip(label: Text('EXIF Stripped')),
              ],
            ),
            const SizedBox(height: 8),
            Text(fast.disclaimer, style: Theme.of(context).textTheme.bodySmall),
          ],
        ),
      ),
    );
  }
}

class _FabricAndQualitySection extends StatelessWidget {
  final DeepScanResult deep;

  const _FabricAndQualitySection({required this.deep});

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        'Fabric Estimate: ${deep.primaryFabric.replaceAll('_', ' ')}',
                        style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold),
                      ),
                    ),
                    ConfidenceBadge(confidence: deep.fabricConfidence, isEstimated: true),
                  ],
                ),
                const SizedBox(height: 6),
                if (deep.ocrFused)
                  const Padding(
                    padding: EdgeInsets.only(bottom: 4),
                    child: Text('Care-label OCR fiber % fused with visual weave prediction.', style: TextStyle(fontWeight: FontWeight.w600)),
                  ),
                Text(deep.textureNotes),
                const SizedBox(height: 6),
                Text(deep.fabricDisclaimer, style: Theme.of(context).textTheme.bodySmall),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        'Quality Assessment (${deep.qualityOverallScore.toStringAsFixed(1)} / 5.0)',
                        style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold),
                      ),
                    ),
                    ConfidenceBadge(confidence: deep.qualityConfidence, isEstimated: true),
                  ],
                ),
                const SizedBox(height: 12),
                ...deep.qualityMetrics.map(
                  (m) => Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Text('${m.name} — ${m.label}', style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
                            Text('${m.score.toStringAsFixed(1)}/5 (${(m.confidence * 100).round()}%)', style: const TextStyle(fontSize: 12)),
                          ],
                        ),
                        const SizedBox(height: 4),
                        LinearProgressIndicator(value: (m.score / 5.0).clamp(0.0, 1.0)),
                      ],
                    ),
                  ),
                ),
                if (deep.qualityCaveats.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  Text(deep.qualityCaveats.join(' '), style: Theme.of(context).textTheme.bodySmall),
                ],
              ],
            ),
          ),
        ),
      ],
    );
  }
}

class _CareSection extends StatelessWidget {
  final Map<String, dynamic> care;

  const _CareSection({required this.care});

  @override
  Widget build(BuildContext context) {
    final warnings = (care['special_warnings'] as List<dynamic>? ?? const []).map((e) => e.toString()).toList();
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Care Guidance', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold)),
            const SizedBox(height: 8),
            Text('Wash: ${care['washing'] ?? ''}'),
            const SizedBox(height: 4),
            Text('Dry: ${care['drying'] ?? ''}'),
            const SizedBox(height: 4),
            Text('Iron: ${care['ironing'] ?? ''}'),
            const SizedBox(height: 4),
            Text('Store: ${care['storage'] ?? ''}'),
            if (warnings.isNotEmpty) ...[
              const SizedBox(height: 8),
              ...warnings.map((w) => Text('• $w', style: const TextStyle(fontSize: 12))),
            ],
          ],
        ),
      ),
    );
  }
}
