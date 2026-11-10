import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:image_picker/image_picker.dart';

import '../../settings/presentation/settings_screen.dart';
import '../application/scan_controller.dart';
import 'photo_tips_sheet.dart';
import 'scan_results_screen.dart';

class CaptureScreen extends ConsumerStatefulWidget {
  const CaptureScreen({super.key});

  @override
  ConsumerState<CaptureScreen> createState() => _CaptureScreenState();
}

class _CaptureScreenState extends ConsumerState<CaptureScreen> {
  final _picker = ImagePicker();
  final _notesController = TextEditingController();
  Uint8List? _primaryBytes;
  Uint8List? _macroBytes;
  Uint8List? _labelBytes;
  String _occasion = 'smart_casual';
  String _season = 'summer';

  @override
  void dispose() {
    _notesController.dispose();
    super.dispose();
  }

  Future<void> _pickImage(ImageSource source, ValueChanged<Uint8List> onPicked) async {
    final file = await _picker.pickImage(source: source, imageQuality: 90, maxWidth: 1600);
    if (file == null) return;
    final bytes = await file.readAsBytes();
    setState(() => onPicked(bytes));
  }

  Future<void> _submitScan() async {
    if (_primaryBytes == null) return;
    await ref.read(scanControllerProvider.notifier).runScan(
          primaryBytes: _primaryBytes!,
          macroBytes: _macroBytes,
          labelBytes: _labelBytes,
          occasion: _occasion,
          season: _season,
          notes: _notesController.text.trim().isEmpty ? null : _notesController.text.trim(),
        );
    if (!mounted) return;
    Navigator.of(context).push(
      MaterialPageRoute<void>(builder: (_) => const ScanResultsScreen()),
    );
  }

  @override
  Widget build(BuildContext context) {
    final scanState = ref.watch(scanControllerProvider);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Scan Garment'),
        actions: [
          IconButton(
            tooltip: 'Photo Tips',
            icon: const Icon(Icons.lightbulb_outline),
            onPressed: () {
              showModalBottomSheet<void>(
                context: context,
                builder: (_) => const PhotoTipsSheet(),
              );
            },
          ),
          IconButton(
            tooltip: 'Privacy & Settings',
            icon: const Icon(Icons.settings_outlined),
            onPressed: () {
              Navigator.of(context).push(
                MaterialPageRoute<void>(builder: (_) => const SettingsScreen()),
              );
            },
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      const Icon(Icons.camera_alt_outlined, color: Color(0xFF1E2D4C)),
                      const SizedBox(width: 8),
                      Text(
                        '1. Garment Photo (Required)',
                        style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w600),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  const Text('Shoot in indirect daylight against a plain background. EXIF & GPS tags are stripped automatically.'),
                  const SizedBox(height: 12),
                  if (_primaryBytes != null)
                    ClipRRect(
                      borderRadius: BorderRadius.circular(12),
                      child: Image.memory(_primaryBytes!, height: 180, width: double.infinity, fit: BoxFit.cover),
                    ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: OutlinedButton.icon(
                          icon: const Icon(Icons.photo_camera),
                          label: const Text('Camera'),
                          onPressed: () => _pickImage(ImageSource.camera, (b) => _primaryBytes = b),
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: OutlinedButton.icon(
                          icon: const Icon(Icons.photo_library),
                          label: const Text('Gallery'),
                          onPressed: () => _pickImage(ImageSource.gallery, (b) => _primaryBytes = b),
                        ),
                      ),
                    ],
                  ),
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
                  Text(
                    '2. Optional Precision Boosters',
                    style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w600),
                  ),
                  const SizedBox(height: 8),
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    leading: const Icon(Icons.zoom_in),
                    title: const Text('Macro Weave Close-Up'),
                    subtitle: Text(_macroBytes != null ? 'Added — improves weave & stitching confidence' : 'Optional 10–15 cm weave photo'),
                    trailing: TextButton(
                      onPressed: () => _pickImage(ImageSource.gallery, (b) => _macroBytes = b),
                      child: Text(_macroBytes != null ? 'Change' : 'Add'),
                    ),
                  ),
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    leading: const Icon(Icons.label_outline),
                    title: const Text('Care / Handloom Label'),
                    subtitle: Text(_labelBytes != null ? 'Added — will fuse OCR fiber %' : 'Optional care tag photo'),
                    trailing: TextButton(
                      onPressed: () => _pickImage(ImageSource.gallery, (b) => _labelBytes = b),
                      child: Text(_labelBytes != null ? 'Change' : 'Add'),
                    ),
                  ),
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
                  Text('3. Context (Optional)', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w600)),
                  const SizedBox(height: 12),
                  DropdownButtonFormField<String>(
                    value: _occasion,
                    decoration: const InputDecoration(labelText: 'Occasion', border: OutlineInputBorder()),
                    items: const [
                      DropdownMenuItem(value: 'casual', child: Text('Casual')),
                      DropdownMenuItem(value: 'smart_casual', child: Text('Smart Casual')),
                      DropdownMenuItem(value: 'business_formal', child: Text('Business / Office')),
                      DropdownMenuItem(value: 'festive', child: Text('Festive / Cultural')),
                      DropdownMenuItem(value: 'ceremonial', child: Text('Wedding / Ceremonial')),
                    ],
                    onChanged: (v) => setState(() => _occasion = v ?? 'smart_casual'),
                  ),
                  const SizedBox(height: 12),
                  DropdownButtonFormField<String>(
                    value: _season,
                    decoration: const InputDecoration(labelText: 'Season / Climate', border: OutlineInputBorder()),
                    items: const [
                      DropdownMenuItem(value: 'summer', child: Text('Summer / Warm')),
                      DropdownMenuItem(value: 'monsoon', child: Text('Monsoon / Humid')),
                      DropdownMenuItem(value: 'winter', child: Text('Winter / Cool')),
                      DropdownMenuItem(value: 'all_season', child: Text('All Season')),
                    ],
                    onChanged: (v) => setState(() => _season = v ?? 'summer'),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: _notesController,
                    decoration: const InputDecoration(
                      labelText: 'Garment notes (e.g., khadi kurta, jamdani saree)',
                      border: OutlineInputBorder(),
                    ),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 20),
          ElevatedButton.icon(
            icon: const Icon(Icons.auto_awesome),
            label: Text(scanState.isUploading ? 'Uploading & Running Fast Pass...' : 'Analyze Garment'),
            onPressed: (_primaryBytes == null || scanState.isUploading) ? null : _submitScan,
          ),
        ],
      ),
    );
  }
}
