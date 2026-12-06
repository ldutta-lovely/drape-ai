import { Maximize2, Sun, Tag, ZoomIn, X } from 'lucide-react';

interface PhotoTipsModalProps {
  open: boolean;
  onClose: () => void;
}

const TIPS = [
  {
    icon: Sun,
    title: 'Indirect Daylight',
    body: 'Avoid harsh camera flash or warm tungsten glare so indigo, ivory, and metallic zari colors stay accurate.',
  },
  {
    icon: Maximize2,
    title: 'Flat, Contrasting Background',
    body: 'Lay sarees, kurtas, shirts, or trousers flat on a plain sheet or hang evenly so silhouette edges segment cleanly.',
  },
  {
    icon: ZoomIn,
    title: 'Optional Macro Close-Up (10–15 cm)',
    body: 'Boosts weave density, pilling, and stitching confidence on khadi, jamdani, silk, linen, or denim.',
  },
  {
    icon: Tag,
    title: 'Optional Care Label Photo',
    body: 'Lets PaddleOCR extract printed fiber percentages (e.g., 70% Cotton / 30% Silk) and fuse them with visual predictions.',
  },
];

export function PhotoTipsModal({ open, onClose }: PhotoTipsModalProps) {
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#1E2D4C]/45 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="photo-tips-title"
    >
      <div className="w-full max-w-lg rounded-2xl border border-[#DFD4C2] bg-[#FAF7F2] p-6 shadow-2xl">
        <div className="mb-4 flex items-start justify-between gap-4">
          <div>
            <p className="text-xs font-semibold tracking-widest text-[#B85D3B] uppercase">
              Capture Guide
            </p>
            <h2 id="photo-tips-title" className="text-2xl font-bold text-[#1E2D4C]">
              Tips for Accurate Textile Analysis
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-[#EDE6DA] bg-white p-1.5 text-[#5C6577] transition hover:text-[#1E2D4C]"
            aria-label="Close tips"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-3">
          {TIPS.map((tip) => {
            const Icon = tip.icon;
            return (
              <div
                key={tip.title}
                className="flex items-start gap-3.5 rounded-xl border border-[#EDE6DA] bg-white p-3.5"
              >
                <div className="rounded-lg bg-[#F6E6DF] p-2 text-[#B85D3B]">
                  <Icon className="h-4 w-4" />
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-[#1E2D4C]">{tip.title}</h3>
                  <p className="mt-0.5 text-xs leading-relaxed text-[#5C6577]">{tip.body}</p>
                </div>
              </div>
            );
          })}
        </div>

        <div className="mt-5 flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl bg-[#1E2D4C] px-4 py-2 text-sm font-semibold text-white transition hover:bg-[#2D4068]"
          >
            Got it
          </button>
        </div>
      </div>
    </div>
  );
}

