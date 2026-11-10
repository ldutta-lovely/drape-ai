import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../scan/presentation/widgets/outfit_card.dart';
import '../application/wardrobe_controller.dart';

class OutfitBuilderScreen extends ConsumerStatefulWidget {
  const OutfitBuilderScreen({super.key});

  @override
  ConsumerState<OutfitBuilderScreen> createState() => _OutfitBuilderScreenState();
}

class _OutfitBuilderScreenState extends ConsumerState<OutfitBuilderScreen> {
  final _titleCtrl = TextEditingController();
  String _occasion = 'smart_casual';
  String _season = 'summer';

  @override
  void initState() {
    super.initState();
    Future.microtask(() => ref.read(wardrobeControllerProvider.notifier).loadGarments());
  }

  @override
  void dispose() {
    _titleCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final state = ref.watch(wardrobeControllerProvider);
    final ctrl = ref.read(wardrobeControllerProvider.notifier);

    return Scaffold(
      appBar: AppBar(title: const Text('Outfit Builder')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const Text(
            'Select 2 or more garments from your wardrobe to test color harmony, texture contrast, silhouette balance, formality & seasonal fit.',
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _titleCtrl,
            decoration: const InputDecoration(
              labelText: 'Outfit name (optional)',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: DropdownButtonFormField<String>(
                  value: _occasion,
                  decoration: const InputDecoration(labelText: 'Occasion', border: OutlineInputBorder()),
                  items: const [
                    DropdownMenuItem(value: 'casual', child: Text('Casual')),
                    DropdownMenuItem(value: 'smart_casual', child: Text('Smart Casual')),
                    DropdownMenuItem(value: 'business_formal', child: Text('Business')),
                    DropdownMenuItem(value: 'festive', child: Text('Festive')),
                  ],
                  onChanged: (v) => setState(() => _occasion = v ?? 'smart_casual'),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: DropdownButtonFormField<String>(
                  value: _season,
                  decoration: const InputDecoration(labelText: 'Season', border: OutlineInputBorder()),
                  items: const [
                    DropdownMenuItem(value: 'summer', child: Text('Summer')),
                    DropdownMenuItem(value: 'monsoon', child: Text('Monsoon')),
                    DropdownMenuItem(value: 'winter', child: Text('Winter')),
                    DropdownMenuItem(value: 'all_season', child: Text('All Season')),
                  ],
                  onChanged: (v) => setState(() => _season = v ?? 'summer'),
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          if (state.garments.isEmpty)
            const Card(
              child: Padding(
                padding: EdgeInsets.all(16),
                child: Text('Save garments to your Wardrobe first to mix and match outfits here.'),
              ),
            )
          else
            GridView.builder(
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              itemCount: state.garments.length,
              gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                crossAxisCount: 2,
                mainAxisSpacing: 8,
                crossAxisSpacing: 8,
                childAspectRatio: 1.45,
              ),
              itemBuilder: (ctx, idx) {
                final g = state.garments[idx];
                final selected = state.builderSelectedIds.contains(g.id);
                return InkWell(
                  onTap: () => ctrl.toggleBuilderSelection(g.id),
                  borderRadius: BorderRadius.circular(14),
                  child: Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: selected ? const Color(0xFFE8EEF7) : Colors.white,
                      borderRadius: BorderRadius.circular(14),
                      border: Border.all(
                        color: selected ? const Color(0xFF1E2D4C) : const Color(0xFFEDE6DA),
                        width: selected ? 2 : 1,
                      ),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Row(
                          children: [
                            Expanded(
                              child: Text(
                                g.garmentType.replaceAll('_', ' ').toUpperCase(),
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
                              ),
                            ),
                            if (selected) const Icon(Icons.check_circle, size: 18, color: Color(0xFF1E2D4C)),
                          ],
                        ),
                        const SizedBox(height: 4),
                        Text(
                          '${g.displayColor} • ${g.primaryFabric.replaceAll('_', ' ')}',
                          maxLines: 2,
                          style: const TextStyle(fontSize: 12),
                        ),
                      ],
                    ),
                  ),
                );
              },
            ),
          const SizedBox(height: 14),
          ElevatedButton.icon(
            icon: const Icon(Icons.style_outlined),
            label: Text(
              state.builderSelectedIds.length < 2
                  ? 'Select at least 2 garments (${state.builderSelectedIds.length}/2)'
                  : 'Check Compatibility & Build Outfit (${state.builderSelectedIds.length})',
            ),
            onPressed: (state.builderSelectedIds.length < 2 || state.isLoading)
                ? null
                : () => ctrl.buildCustomOutfit(
                      title: _titleCtrl.text.trim().isEmpty ? null : _titleCtrl.text.trim(),
                      occasion: _occasion,
                      season: _season,
                    ),
          ),
          if (state.error != null)
            Padding(
              padding: const EdgeInsets.only(top: 10),
              child: Text(state.error!, style: const TextStyle(color: Colors.red)),
            ),
          if (state.builtOutfit != null) ...[
            const SizedBox(height: 16),
            Text(
              'Built Outfit Score & Explanation',
              style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 8),
            OutfitCard(
              outfit: state.builtOutfit!,
              onFeedback: (action) async {
                await ctrl.sendFeedback(state.builtOutfit!.id, action);
                if (context.mounted) {
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(content: Text('Saved "$action" feedback')),
                  );
                }
              },
            ),
          ],
        ],
      ),
    );
  }
}
