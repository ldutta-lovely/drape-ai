import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/widgets/confidence_badge.dart';
import '../../scan/presentation/widgets/outfit_card.dart';
import '../../settings/presentation/settings_screen.dart';
import '../application/wardrobe_controller.dart';
import '../domain/wardrobe_entities.dart';

class WardrobeScreen extends ConsumerStatefulWidget {
  const WardrobeScreen({super.key});

  @override
  ConsumerState<WardrobeScreen> createState() => _WardrobeScreenState();
}

class _WardrobeScreenState extends ConsumerState<WardrobeScreen> {
  final _searchCtrl = TextEditingController();

  @override
  void initState() {
    super.initState();
    Future.microtask(() => ref.read(wardrobeControllerProvider.notifier).loadGarments());
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final state = ref.watch(wardrobeControllerProvider);
    final ctrl = ref.read(wardrobeControllerProvider.notifier);

    return Scaffold(
      appBar: AppBar(
        title: const Text('My Wardrobe'),
        actions: [
          IconButton(
            tooltip: 'Refresh',
            icon: const Icon(Icons.refresh),
            onPressed: () => ctrl.loadGarments(culturalCategory: state.activeCategoryFilter, query: _searchCtrl.text),
          ),
          IconButton(
            tooltip: 'Settings',
            icon: const Icon(Icons.settings_outlined),
            onPressed: () => Navigator.of(context).push(
              MaterialPageRoute<void>(builder: (_) => const SettingsScreen()),
            ),
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          TextField(
            controller: _searchCtrl,
            decoration: InputDecoration(
              hintText: 'Search fabric, color, kurta, saree...',
              prefixIcon: const Icon(Icons.search),
              border: const OutlineInputBorder(),
              suffixIcon: IconButton(
                icon: const Icon(Icons.arrow_forward),
                onPressed: () => ctrl.loadGarments(
                  culturalCategory: state.activeCategoryFilter,
                  query: _searchCtrl.text.trim(),
                ),
              ),
            ),
            onSubmitted: (v) => ctrl.loadGarments(
              culturalCategory: state.activeCategoryFilter,
              query: v.trim(),
            ),
          ),
          const SizedBox(height: 12),
          Wrap(
            spacing: 8,
            children: [
              FilterChip(
                label: const Text('All'),
                selected: state.activeCategoryFilter == null,
                onSelected: (_) => ctrl.loadGarments(culturalCategory: null, query: _searchCtrl.text.trim()),
              ),
              FilterChip(
                label: const Text('South Asian'),
                selected: state.activeCategoryFilter == 'south_asian',
                onSelected: (_) => ctrl.loadGarments(culturalCategory: 'south_asian', query: _searchCtrl.text.trim()),
              ),
              FilterChip(
                label: const Text('Global'),
                selected: state.activeCategoryFilter == 'global',
                onSelected: (_) => ctrl.loadGarments(culturalCategory: 'global', query: _searchCtrl.text.trim()),
              ),
            ],
          ),
          const SizedBox(height: 12),
          ElevatedButton.icon(
            icon: const Icon(Icons.auto_awesome),
            label: Text(
              state.garments.length < 2
                  ? 'Save 2+ garments for Outfits From What I Own'
                  : 'Outfits From What I Own (${state.garments.length} items)',
            ),
            onPressed: (state.garments.length < 2 || state.isLoading)
                ? null
                : () => ctrl.generateOutfitsFromOwn(),
          ),
          if (state.error != null)
            Padding(
              padding: const EdgeInsets.only(top: 10),
              child: Text(state.error!, style: const TextStyle(color: Colors.red)),
            ),
          if (state.ownOutfits.isNotEmpty) ...[
            const SizedBox(height: 16),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(
                  'Outfits From What I Own',
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold),
                ),
                if (state.feedbackApplied)
                  const Chip(label: Text('Personalized via feedback')),
              ],
            ),
            const SizedBox(height: 8),
            ...state.ownOutfits.map(
              (o) => OutfitCard(
                outfit: o,
                onFeedback: (action) async {
                  await ctrl.sendFeedback(o.id, action);
                  if (context.mounted) {
                    ScaffoldMessenger.of(context).showSnackBar(
                      SnackBar(content: Text('Recorded "$action" — future suggestions will re-rank')),
                    );
                  }
                },
              ),
            ),
          ],
          const SizedBox(height: 16),
          Text(
            'Saved Garments (${state.garments.length})',
            style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 8),
          if (state.isLoading && state.garments.isEmpty)
            const Center(child: Padding(padding: EdgeInsets.all(24), child: CircularProgressIndicator()))
          else if (state.garments.isEmpty)
            const Card(
              child: Padding(
                padding: EdgeInsets.all(20),
                child: Text('Your digital wardrobe is empty. Scan a garment and tap "Save to Wardrobe".'),
              ),
            )
          else
            GridView.builder(
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              itemCount: state.garments.length,
              gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                crossAxisCount: 2,
                mainAxisSpacing: 10,
                crossAxisSpacing: 10,
                childAspectRatio: 0.78,
              ),
              itemBuilder: (ctx, idx) => _WardrobeGridTile(
                garment: state.garments[idx],
                onFindOutfits: () => ctrl.generateOutfitsFromOwn(anchorGarmentId: state.garments[idx].id),
                onRemove: () => ctrl.removeGarment(state.garments[idx].id),
              ),
            ),
        ],
      ),
    );
  }
}

class _WardrobeGridTile extends StatelessWidget {
  final WardrobeGarment garment;
  final VoidCallback onFindOutfits;
  final VoidCallback onRemove;

  const _WardrobeGridTile({
    required this.garment,
    required this.onFindOutfits,
    required this.onRemove,
  });

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(10),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    garment.garmentType.replaceAll('_', ' ').toUpperCase(),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
                  ),
                ),
                IconButton(
                  icon: const Icon(Icons.close, size: 16),
                  tooltip: 'Remove from wardrobe',
                  onPressed: onRemove,
                  padding: EdgeInsets.zero,
                  constraints: const BoxConstraints(),
                ),
              ],
            ),
            const SizedBox(height: 4),
            Text('${garment.displayColor} • ${garment.primaryFabric.replaceAll('_', ' ')}', maxLines: 2),
            const SizedBox(height: 6),
            ConfidenceBadge(confidence: garment.fabricConfidence, isEstimated: true),
            const Spacer(),
            SizedBox(
              width: double.infinity,
              child: OutlinedButton(
                onPressed: onFindOutfits,
                child: const Text('Pair This', style: TextStyle(fontSize: 12)),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
