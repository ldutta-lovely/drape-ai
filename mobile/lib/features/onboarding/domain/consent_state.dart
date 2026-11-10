import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/config/app_config.dart';
import '../../../core/network/api_client.dart';

class AuthConsentState {
  final bool isAuthenticated;
  final bool hasEssentialConsent;
  final bool mlTrainingOptIn;
  final bool analyticsOptIn;
  final String? userId;
  final String? email;
  final bool isBusy;
  final String? error;

  const AuthConsentState({
    this.isAuthenticated = false,
    this.hasEssentialConsent = false,
    this.mlTrainingOptIn = false,
    this.analyticsOptIn = false,
    this.userId,
    this.email,
    this.isBusy = false,
    this.error,
  });

  AuthConsentState copyWith({
    bool? isAuthenticated,
    bool? hasEssentialConsent,
    bool? mlTrainingOptIn,
    bool? analyticsOptIn,
    String? userId,
    String? email,
    bool? isBusy,
    String? error,
  }) {
    return AuthConsentState(
      isAuthenticated: isAuthenticated ?? this.isAuthenticated,
      hasEssentialConsent: hasEssentialConsent ?? this.hasEssentialConsent,
      mlTrainingOptIn: mlTrainingOptIn ?? this.mlTrainingOptIn,
      analyticsOptIn: analyticsOptIn ?? this.analyticsOptIn,
      userId: userId ?? this.userId,
      email: email ?? this.email,
      isBusy: isBusy ?? this.isBusy,
      error: error,
    );
  }
}

final appConfigProvider = Provider<AppConfig>((ref) => const AppConfig());

final apiClientProvider = Provider<DrapeApiClient>((ref) {
  final cfg = ref.watch(appConfigProvider);
  return DrapeApiClient(baseUrl: cfg.apiBaseUrl);
});

class AuthConsentNotifier extends StateNotifier<AuthConsentState> {
  final DrapeApiClient _api;

  AuthConsentNotifier(this._api) : super(const AuthConsentState());

  Future<void> signInWithDevToken({
    required String email,
    required String displayName,
  }) async {
    state = state.copyWith(isBusy: true, error: null);
    try {
      final resp = await _api.issueDevToken(email: email, displayName: displayName);
      state = state.copyWith(
        isAuthenticated: true,
        userId: resp['user_id'] as String?,
        email: email,
        isBusy: false,
      );
    } catch (e) {
      state = state.copyWith(isBusy: false, error: e.toString());
    }
  }

  void setBearerTokenManually(String token, {String? email}) {
    _api.setBearerToken(token);
    state = state.copyWith(isAuthenticated: true, email: email, error: null);
  }

  Future<bool> saveConsent({
    required bool essentialProcessing,
    required bool mlTrainingOptIn,
    required bool analyticsOptIn,
  }) async {
    state = state.copyWith(isBusy: true, error: null);
    try {
      await _api.submitConsent(
        essentialProcessing: essentialProcessing,
        mlTrainingOptIn: mlTrainingOptIn,
        analyticsOptIn: analyticsOptIn,
      );
      state = state.copyWith(
        hasEssentialConsent: essentialProcessing,
        mlTrainingOptIn: mlTrainingOptIn,
        analyticsOptIn: analyticsOptIn,
        isBusy: false,
      );
      return true;
    } catch (e) {
      state = state.copyWith(isBusy: false, error: e.toString());
      return false;
    }
  }

  Future<Map<String, dynamic>> exportData() => _api.exportMyData();

  Future<void> deleteAccount() async {
    state = state.copyWith(isBusy: true, error: null);
    try {
      await _api.deleteMyAccount();
      state = const AuthConsentState();
    } catch (e) {
      state = state.copyWith(isBusy: false, error: e.toString());
      rethrow;
    }
  }
}

final authConsentProvider = StateNotifierProvider<AuthConsentNotifier, AuthConsentState>((ref) {
  return AuthConsentNotifier(ref.watch(apiClientProvider));
});
