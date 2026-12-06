import React, { useEffect, useId, useMemo, useState } from 'react';
import { ImagePlus, X } from 'lucide-react';
import { formatBytes } from '../lib/format';

const ALLOWED_TYPES = new Set(['image/jpeg', 'image/png', 'image/webp']);
const MAX_FILE_BYTES = 10 * 1024 * 1024;

interface ImageDropSlotProps {
  title: string;
  subtitle: string;
  required?: boolean;
  file: File | null;
  onFileChange: (file: File | null) => void;
  onValidationError?: (message: string) => void;
  compact?: boolean;
}

export function ImageDropSlot({
  title,
  subtitle,
  required = false,
  file,
  onFileChange,
  onValidationError,
  compact = false,
}: ImageDropSlotProps) {
  const inputId = useId();
  const [dragging, setDragging] = useState(false);

  const previewUrl = useMemo(() => {
    if (!file) return null;
    return URL.createObjectURL(file);
  }, [file]);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const validateAndAccept = (candidate: File | undefined) => {
    if (!candidate) return;
    if (!ALLOWED_TYPES.has(candidate.type)) {
      onValidationError?.('Please choose a JPEG, PNG, or WEBP image.');
      return;
    }
    if (candidate.size > MAX_FILE_BYTES) {
      onValidationError?.(`"${candidate.name}" exceeds the 10 MB per-image limit.`);
      return;
    }
    onFileChange(candidate);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    validateAndAccept(e.dataTransfer.files?.[0]);
  };

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={handleDrop}
      className={`group relative rounded-2xl border-2 border-dashed transition ${
        dragging
          ? 'border-[#B85D3B] bg-[#F6E6DF]/50'
          : file
            ? 'border-[#3E6B5C]/40 bg-white'
            : 'border-[#DFD4C2] bg-[#FAF7F2]/60 hover:border-[#1E2D4C]/40 hover:bg-white'
      } ${compact ? 'p-3.5' : 'p-5'}`}
    >
      <input
        id={inputId}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        className="sr-only"
        onChange={(e) => {
          validateAndAccept(e.target.files?.[0]);
          e.target.value = '';
        }}
      />

      {file && previewUrl ? (
        <div className="flex items-center gap-3.5">
          <img
            src={previewUrl}
            alt={title}
            className={`shrink-0 rounded-xl border border-[#EDE6DA] object-cover ${
              compact ? 'h-16 w-16' : 'h-24 w-24'
            }`}
          />
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <span className="text-xs font-bold tracking-wide text-[#3E6B5C] uppercase">
                {title}
              </span>
            </div>
            <p className="mt-0.5 truncate text-sm font-semibold text-[#1E2D4C]">{file.name}</p>
            <p className="font-mono text-[11px] text-[#5C6577]">{formatBytes(file.size)}</p>
            <div className="mt-2 flex items-center gap-3">
              <label
                htmlFor={inputId}
                className="cursor-pointer text-xs font-semibold text-[#1E2D4C] underline underline-offset-4 hover:text-[#B85D3B]"
              >
                Replace
              </label>
              <button
                type="button"
                onClick={() => onFileChange(null)}
                className="inline-flex items-center gap-1 text-xs font-semibold text-[#5C6577] hover:text-red-700"
              >
                <X className="h-3.5 w-3.5" />
                Remove
              </button>
            </div>
          </div>
        </div>
      ) : (
        <label
          htmlFor={inputId}
          className={`flex cursor-pointer flex-col items-center justify-center text-center ${
            compact ? 'py-2' : 'py-5'
          }`}
        >
          <div className="mb-2 flex h-10 w-10 items-center justify-center rounded-xl bg-white text-[#1E2D4C] shadow-xs ring-1 ring-[#EDE6DA] transition group-hover:scale-105 group-hover:text-[#B85D3B]">
            <ImagePlus className="h-5 w-5" />
          </div>
          <div className="flex items-center gap-1.5">
            <span className="text-sm font-semibold text-[#1E2D4C]">{title}</span>
            {required && (
              <span className="rounded-full bg-[#B85D3B]/15 px-2 py-0.5 text-[10px] font-bold text-[#B85D3B] uppercase">
                Required
              </span>
            )}
          </div>
          <p className="mt-1 max-w-xs text-xs leading-relaxed text-[#5C6577]">{subtitle}</p>
        </label>
      )}
    </div>
  );
}

