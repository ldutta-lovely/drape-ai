import 'package:flutter/material.dart';

import '../../../../core/widgets/confidence_badge.dart';
import '../../domain/scan_entities.dart';

class OutfitCard extends StatelessWidget {
  final OutfitSuggestion outfit;
  final ValueChanged<String> onFeedback;

  const OutfitCard({
    super.key,
    required this.outfit,
    required this.onFeedback,
  });

  @override
  Widget build(BuildContext context) {
    final exp = outfit.explanation;
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    outfit.title,
                    style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700),
                  ),
                ),
                ConfidenceBadge(confidence: outfit.confidence, isEstimated: false, prefix: 'Match'),
              ],
            ),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 6,
              children: outfit.items.map((item) {
                final type = (item['garment_type'] ?? '').toString().replaceAll('_', ' ');
                final color = item['color'] ?? '';
                final fabric = item['fabric'] ?? '';
                return Chip(label: Text('$color $type ($fabric)'));
              }).toList(),
            ),
            const SizedBox(height: 8),
            if (exp['overall_summary'] != null)
              Text(exp['overall_summary']!, style: const TextStyle(fontWeight: FontWeight.w500)),
            const SizedBox(height: 8),
            ExpansionTile(
              tilePadding: EdgeInsets.zero,
              title: const Text('Why this works', style: TextStyle(fontWeight: FontWeight.w600, fontSize: 14)),
              children: [
                _AxisLine('Color Harmony', exp['color'] ?? ''),
                _AxisLine('Texture Contrast', exp['texture_contrast'] ?? ''),
                _AxisLine('Silhouette & Proportion', exp['silhouette_proportion'] ?? ''),
                _AxisLine('Formality', exp['formality'] ?? ''),
                _AxisLine('Season & Weather', exp['season'] ?? ''),
              ],
            ),
            Wrap(
              alignment: WrapAlignment.end,
              spacing: 4,
              children: [
                TextButton.icon(
                  icon: const Icon(Icons.thumb_up_alt_outlined, size: 18),
                  label: const Text('Like'),
                  onPressed: () => onFeedback('like'),
                ),
                TextButton.icon(
                  icon: const Icon(Icons.thumb_down_alt_outlined, size: 18),
                  label: const Text('Dislike'),
                  onPressed: () => onFeedback('dislike'),
                ),
                TextButton.icon(
                  icon: const Icon(Icons.bookmark_border, size: 18),
                  label: const Text('Save'),
                  onPressed: () => onFeedback('save'),
                ),
                TextButton.icon(
                  icon: const Icon(Icons.checkroom_outlined, size: 18),
                  label: const Text('Wear'),
                  onPressed: () => onFeedback('wear'),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _AxisLine extends StatelessWidget {
  final String title;
  final String body;

  const _AxisLine(this.title, this.body);

  @override
  Widget build(BuildContext context) {
    if (body.isEmpty) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 110,
            child: Text(title, style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 12)),
          ),
          Expanded(child: Text(body, style: const TextStyle(fontSize: 13))),
        ],
      ),
    );
  }
}
