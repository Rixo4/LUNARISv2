"use client";

import React from "react";
import { Keyboard, X } from "lucide-react";

const SHORTCUTS = [
  { keys: "Ctrl + K", desc: "Open global fuzzy Command Palette" },
  { keys: "1", desc: "Switch central viewport to 3D Lunar Globe (IAU_2015:30100)" },
  { keys: "2", desc: "Switch central viewport to 2D Regional Canvas" },
  { keys: "3", desc: "Switch central viewport to DEM-Derived 3D Terrain" },
  { keys: "F", desc: "Fit active lunar region / reset regional camera" },
  { keys: "Ctrl + Z", desc: "Undo last vertex change inside Polygon Editor" },
  { keys: "Ctrl + Shift + Z", desc: "Redo vertex change inside Polygon Editor" },
  { keys: "Escape", desc: "Close open dialogs, Command Palette, or cancel polygon draft" },
  { keys: "?", desc: "Open / close this Keyboard Shortcuts reference dialog" },
];

export function KeyboardShortcutsModal({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="LUNARIS Keyboard Shortcuts"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="w-full max-w-md rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-2xl">
        <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-4 py-3">
          <div className="flex items-center gap-2">
            <Keyboard className="h-4 w-4 text-[var(--accent-primary)]" />
            <h2 className="font-display text-sm font-semibold">Keyboard Shortcuts</h2>
          </div>
          <button
            type="button"
            aria-label="Close keyboard shortcuts"
            onClick={onClose}
            className="rounded p-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="divide-y divide-[var(--border-subtle)]/50 p-4 text-xs">
          {SHORTCUTS.map((s) => (
            <div key={s.keys} className="flex items-center justify-between gap-3 py-2">
              <span className="text-[var(--text-secondary)]">{s.desc}</span>
              <kbd className="shrink-0 rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-0.5 font-mono-tech text-[10px] text-[var(--accent-primary)]">
                {s.keys}
              </kbd>
            </div>
          ))}
        </div>

        <div className="border-t border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-4 py-2.5 text-[10px] text-[var(--text-secondary)]">
          Single-key shortcuts pause automatically while typing inside form inputs or textareas, and never submit
          destructive review mutations silently.
        </div>
      </div>
    </div>
  );
}
