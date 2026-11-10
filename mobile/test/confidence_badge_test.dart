import 'package:drapeai_mobile/core/widgets/confidence_badge.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('ConfidenceBadge renders estimated label and rounded percentage', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: ConfidenceBadge(confidence: 0.84, isEstimated: true),
        ),
      ),
    );

    expect(find.text('Estimated • 84% conf.'), findsOneWidget);
  });

  testWidgets('ConfidenceBadge renders prefix when supplied', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: ConfidenceBadge(confidence: 0.91, isEstimated: false, prefix: 'Match'),
        ),
      ),
    );

    expect(find.text('Match: 91% conf.'), findsOneWidget);
  });
}
