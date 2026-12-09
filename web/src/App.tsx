import { useCallback, useEffect, useState } from 'react';
import { Loader2 } from 'lucide-react';
import { AppShell, type NavTab } from './components/AppShell';
import { AuthScreen } from './components/AuthScreen';
import { ConsentGate } from './components/ConsentGate';
import { ErrorBoundary } from './components/ErrorBoundary';
import { ToastProvider } from './components/Toast';
import { AuthProvider, useAuth } from './context/AuthContext';
import { drapeApi } from './lib/api';
import { OutfitBuilderPage } from './pages/OutfitBuilderPage';
import { PrivacySettingsPage } from './pages/PrivacySettingsPage';
import { ScanStudioPage } from './pages/ScanStudioPage';
import { WardrobePage } from './pages/WardrobePage';
import type { WardrobeGarmentResponse } from './types/api';

function DrapeWorkspace() {
  const { token, user, isLoading, hasEssentialConsent } = useAuth();
  const [activeTab, setActiveTab] = useState<NavTab>('scan');
  const [savedGarmentIds, setSavedGarmentIds] = useState<Set<string>>(new Set());

  const syncSavedIdsFromList = useCallback((garments: WardrobeGarmentResponse[]) => {
    setSavedGarmentIds(new Set(garments.map((g) => g.id)));
  }, []);

  const markGarmentSaved = useCallback((garmentId: string) => {
    setSavedGarmentIds((prev) => {
      const next = new Set(prev);
      next.add(garmentId);
      return next;
    });
  }, []);

  useEffect(() => {
    if (!token || !hasEssentialConsent) return;
    drapeApi
      .listWardrobeGarments(token, { limit: 100 })
      .then((res) => syncSavedIdsFromList(res.items))
      .catch(() => {
        // Non-fatal preload
      });
  }, [token, hasEssentialConsent, syncSavedIdsFromList]);

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FAF7F2] text-sm text-[#5C6577]">
        <Loader2 className="mr-2 h-5 w-5 animate-spin text-[#B85D3B]" />
        Initializing DrapeAI Studio...
      </div>
    );
  }

  if (!token || !user) {
    return <AuthScreen />;
  }

  if (!hasEssentialConsent) {
    return <ConsentGate />;
  }

  return (
    <AppShell activeTab={activeTab} onTabChange={setActiveTab}>
      {activeTab === 'scan' && (
        <ScanStudioPage
          savedGarmentIds={savedGarmentIds}
          onMarkGarmentSaved={markGarmentSaved}
        />
      )}
      {activeTab === 'wardrobe' && (
        <WardrobePage
          onGarmentsSynced={syncSavedIdsFromList}
          onNavigateToScan={() => setActiveTab('scan')}
        />
      )}
      {activeTab === 'builder' && <OutfitBuilderPage />}
      {activeTab === 'settings' && <PrivacySettingsPage />}
    </AppShell>
  );
}

export default function App() {
  return (
    <ToastProvider>
      <ErrorBoundary>
        <AuthProvider>
          <DrapeWorkspace />
        </AuthProvider>
      </ErrorBoundary>
    </ToastProvider>
  );
}

