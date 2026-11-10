import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../domain/consent_state.dart';

class AuthScreen extends ConsumerStatefulWidget {
  const AuthScreen({super.key});

  @override
  ConsumerState<AuthScreen> createState() => _AuthScreenState();
}

class _AuthScreenState extends ConsumerState<AuthScreen> {
  final _emailController = TextEditingController(text: 'asha@drapeai.app');
  final _nameController = TextEditingController(text: 'Asha');

  @override
  void dispose() {
    _emailController.dispose();
    _nameController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final state = ref.watch(authConsentProvider);
    final cfg = ref.watch(appConfigProvider);

    return Scaffold(
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Spacer(),
              const Icon(Icons.checkroom_rounded, size: 56, color: Color(0xFF1E2D4C)),
              const SizedBox(height: 16),
              Text(
                'DrapeAI',
                style: Theme.of(context).textTheme.headlineMedium?.copyWith(fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 8),
              Text(
                'Instant garment intelligence, estimated fabric & quality insights, and outfit styling built for global & South Asian wardrobes.',
                style: Theme.of(context).textTheme.bodyMedium,
              ),
              const SizedBox(height: 28),
              TextField(
                controller: _nameController,
                decoration: const InputDecoration(
                  labelText: 'Display name',
                  border: OutlineInputBorder(),
                ),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _emailController,
                keyboardType: TextInputType.emailAddress,
                decoration: const InputDecoration(
                  labelText: 'Email',
                  border: OutlineInputBorder(),
                ),
              ),
              const SizedBox(height: 20),
              if (state.error != null)
                Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: Text(state.error!, style: const TextStyle(color: Colors.red)),
                ),
              if (cfg.enableDevAuth)
                ElevatedButton(
                  onPressed: state.isBusy
                      ? null
                      : () async {
                          await ref.read(authConsentProvider.notifier).signInWithDevToken(
                                email: _emailController.text.trim(),
                                displayName: _nameController.text.trim(),
                              );
                        },
                  child: state.isBusy
                      ? const SizedBox(height: 18, width: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                      : const Text('Continue (Dev Sign-In)'),
                )
              else
                const Text('Configure Supabase or Firebase Auth token provider for production sign-in.'),
              const Spacer(),
            ],
          ),
        ),
      ),
    );
  }
}
