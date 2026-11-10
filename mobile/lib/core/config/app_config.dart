class AppConfig {
  final String apiBaseUrl;
  final bool enableDevAuth;

  const AppConfig({
    this.apiBaseUrl = const String.fromEnvironment(
      'DRAPEAI_API_URL',
      defaultValue: 'http://10.0.2.2:8000/v1',
    ),
    this.enableDevAuth = const bool.fromEnvironment(
      'DRAPEAI_ALLOW_DEV_AUTH',
      defaultValue: true,
    ),
  });
}
