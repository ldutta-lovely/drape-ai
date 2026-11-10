import 'package:flutter/material.dart';

class ConfidenceBadge extends StatelessWidget {
  final double confidence;
  final bool isEstimated;
  final String? prefix;

  const ConfidenceBadge({
    super.key,
    required this.confidence,
    this.isEstimated = true,
    this.prefix,
  });

  @override
  Widget build(BuildContext context) {
    final pct = (confidence * 100).round().clamp(0, 100);
    final Color bgColor;
    final Color fgColor;
    if (confidence >= 0.8) {
      bgColor = const Color(0xFFE6F4EA);
      fgColor = const Color(0xFF1E6F3D);
    } else if (confidence >= 0.6) {
      bgColor = const Color(0xFFFFF4E5);
      fgColor = const Color(0xFF8A5300);
    } else {
      bgColor = const Color(0xFFFCE8E6);
      fgColor = const Color(0xFFA51D24);
    }

    final estLabel = isEstimated ? 'Estimated • ' : '';
    final labelPrefix = prefix != null ? '$prefix: ' : '';

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: bgColor,
        borderRadius: BorderRadius.circular(20),
      ),
      child: Text(
        '$labelPrefix$estLabel$pct% conf.',
        style: TextStyle(
          color: fgColor,
          fontSize: 12,
          fontWeight: FontWeight.w600,
        ),
      ),
    );
  }
}
