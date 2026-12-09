import React from 'react';
import {
  Camera,
  Layers,
  LogOut,
  Shield,
  Shirt,
  Sparkles,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export type NavTab = 'scan' | 'wardrobe' | 'builder' | 'settings';

interface AppShellProps {
  activeTab: NavTab;
  onTabChange: (tab: NavTab) => void;
  children: React.ReactNode;
}

const NAV_ITEMS: Array<{
  id: NavTab;
  label: string;
  subtitle: string;
  icon: React.ComponentType<{ className?: string }>;
}> = [
  { id: 'scan', label: 'Scan Studio', subtitle: 'FAST + DEEP analysis', icon: Camera },
  { id: 'wardrobe', label: 'My Wardrobe', subtitle: 'Catalog & owned outfits', icon: Shirt },
  { id: 'builder', label: 'Outfit Builder', subtitle: '5-axis compatibility lab', icon: Layers },
  { id: 'settings', label: 'Privacy & Profile', subtitle: 'DPDP export & purge', icon: Shield },
];

export function AppShell({ activeTab, onTabChange, children }: AppShellProps) {
  const { user, health, signOut } = useAuth();

  return (
    <div className="min-h-screen bg-[#FAF7F2] text-[#1E2D4C]">
      {/* Top header */}
      <header className="sticky top-0 z-30 border-b border-[#EDE6DA] bg-[#FAF7F2]/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#1E2D4C] text-[#FAF7F2] shadow-xs">
              <Sparkles className="h-4 w-4 text-[#E8A98E]" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-editorial text-2xl leading-none font-bold tracking-tight text-[#1E2D4C]">
                  DrapeAI
                </span>
                <span className="hidden rounded-full border border-[#DFD4C2] bg-white px-2 py-0.5 font-mono text-[10px] font-medium text-[#5C6577] sm:inline-block">
                  {health
                    ? health.llm_provider && health.storage
                      ? `${health.llm_provider} · ${health.storage}`
                      : `v${health.version}`
                    : 'connecting...'}
                </span>
              </div>
              <p className="hidden text-[11px] text-[#5C6577] sm:block">
                Garment &amp; South Asian Textile Intelligence
              </p>
            </div>
          </div>

          {/* Desktop nav tabs */}
          <nav className="hidden items-center gap-1 rounded-2xl border border-[#EDE6DA] bg-white p-1 md:flex">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onTabChange(item.id)}
                  className={`inline-flex items-center gap-2 rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
                    active
                      ? 'bg-[#1E2D4C] text-white shadow-xs'
                      : 'text-[#5C6577] hover:bg-[#FAF7F2] hover:text-[#1E2D4C]'
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>

          {/* User pill + sign out */}
          <div className="flex items-center gap-2">
            <div className="hidden text-right sm:block">
              <p className="text-xs font-semibold text-[#1E2D4C]">
                {user?.profile.display_name || user?.email || 'Studio Guest'}
              </p>
              <p className="text-[11px] text-[#5C6577]">{user?.email || user?.auth_provider}</p>
            </div>
            <button
              type="button"
              onClick={signOut}
              title="Sign out"
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#EDE6DA] bg-white px-3 py-2 text-xs font-semibold text-[#5C6577] transition hover:border-[#B85D3B]/40 hover:text-[#1E2D4C]"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Sign out</span>
            </button>
          </div>
        </div>
      </header>

      {/* Main workspace */}
      <main className="mx-auto max-w-7xl px-4 pt-6 pb-24 sm:px-6 md:pb-12">{children}</main>

      {/* Mobile bottom navigation */}
      <nav className="fixed right-0 bottom-0 left-0 z-30 grid grid-cols-4 border-t border-[#EDE6DA] bg-white/95 backdrop-blur-md md:hidden">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onTabChange(item.id)}
              className={`flex flex-col items-center gap-1 py-2.5 text-[11px] font-semibold ${
                active ? 'text-[#B85D3B]' : 'text-[#5C6577]'
              }`}
            >
              <Icon className="h-4 w-4" />
              <span>{item.label.split(' ')[0]}</span>
            </button>
          );
        })}
      </nav>
    </div>
  );
}
