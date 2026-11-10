import 'package:flutter/material.dart';

class PhotoTipsSheet extends StatelessWidget {
  const PhotoTipsSheet({super.key});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(24, 20, 24, 32),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Tips for Accurate Textile Analysis',
            style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 16),
          const _TipRow(
            icon: Icons.wb_sunny_outlined,
            title: 'Indirect Daylight',
            body: 'Avoid harsh flash or warm tungsten glare so colors and sheen stay true.',
          ),
          const _TipRow(
            icon: Icons.crop_free,
            title: 'Flat, Contrasting Background',
            body: 'Lay sarees, kurtas, or shirts flat on a plain surface or hang evenly.',
          ),
          const _TipRow(
            icon: Icons.zoom_in,
            title: 'Optional Macro Close-Up (10–15 cm)',
            body: 'Increases weave density & stitching confidence on khadi, jamdani, silk, or denim.',
          ),
          const _TipRow(
            icon: Icons.label_outline,
            title: 'Optional Care Label Photo',
            body: 'Lets DrapeAI fuse printed fiber percentages with visual texture predictions.',
          ),
        ],
      ),
    );
  }
}

class _TipRow extends StatelessWidget {
  final IconData icon;
  final String title;
  final String body;

  const _TipRow({required this.icon, required this.title, required this.body});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, color: const Color(0xFFB85D3B)),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: const TextStyle(fontWeight: FontWeight.w600)),
                Text(body, style: Theme.of(context).textTheme.bodySmall),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
