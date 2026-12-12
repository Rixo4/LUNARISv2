"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Command, Lock, Search, X } from "lucide-react";

export interface PaletteCommand {
  id: string;
  label: string;
  category: string;
  shortcut?: string;
  keywords?: string;
  disabled?: boolean;
  disabledReason?: string;
  run: () => void;
}

function fuzzyMatch(query: string, text: string): boolean {
  const q = query.trim().toLowerCase();
  if (!q) return true;
  const target = text.toLowerCase();
  if (target.includes(q)) return true;
  let qi = 0;
  for (let i = 0; i < target.length && qi < q.length; i++) {
    if (target[i] === q[qi]) qi++;
  }
  return qi === q.length;
}

export function CommandPalette({
  open,
  commands,
  reducedMotion,
  onClose,
}: {
  open: boolean;
  commands: PaletteCommand[];
  reducedMotion: boolean;
  onClose: () => void;
}) {
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const filtered = useMemo(
    () =>
      commands.filter((c) =>
        fuzzyMatch(query, `${c.category} ${c.label} ${c.keywords ?? ""}`)
      ),
    [commands, query]
  );

  useEffect(() => {
    if (open) {
      setQuery("");
      setActiveIndex(0);
      setTimeout(() => inputRef.current?.focus(), 10);
    }
  }, [open]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query]);

  const execute = (cmd?: PaletteCommand) => {
    if (!cmd || cmd.disabled) return;
    cmd.run();
    onClose();
  };

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          role="dialog"
          aria-modal="true"
          aria-label="LUNARIS Global Command Palette"
          initial={{ opacity: reducedMotion ? 1 : 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: reducedMotion ? 1 : 0 }}
          transition={{ duration: reducedMotion ? 0 : 0.14 }}
          className="fixed inset-0 z-50 flex items-start justify-center bg-black/70 px-4 pt-20"
          onClick={(e) => {
            if (e.target === e.currentTarget) onClose();
          }}
        >
          <motion.div
            initial={{ opacity: reducedMotion ? 1 : 0, y: reducedMotion ? 0 : -8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: reducedMotion ? 1 : 0, y: reducedMotion ? 0 : -6 }}
            transition={{ duration: reducedMotion ? 0 : 0.16 }}
            className="w-full max-w-xl overflow-hidden rounded-md border border-[var(--border-strong)] bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-2xl"
          >
            <div className="flex items-center gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-well)] px-3 py-2.5">
              <Search className="h-4 w-4 text-[var(--accent-primary)]" />
              <input
                ref={inputRef}
                type="text"
                aria-label="Search workspace commands"
                placeholder="Type a command (e.g. Apollo 17, 3D terrain, export, theme)..."
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "ArrowDown") {
                    e.preventDefault();
                    setActiveIndex((i) => Math.min(Math.max(0, filtered.length - 1), i + 1));
                  } else if (e.key === "ArrowUp") {
                    e.preventDefault();
                    setActiveIndex((i) => Math.max(0, i - 1));
                  } else if (e.key === "Enter") {
                    e.preventDefault();
                    execute(filtered[activeIndex]);
                  } else if (e.key === "Escape") {
                    e.preventDefault();
                    onClose();
                  }
                }}
                className="min-w-0 flex-1 bg-transparent text-sm text-[var(--text-primary)] placeholder:text-[var(--text-secondary)] focus:outline-none"
              />
              <span className="hidden items-center gap-1 rounded-[3px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-1.5 py-0.5 font-mono-tech text-[10px] text-[var(--text-secondary)] sm:inline-flex">
                <Command className="h-2.5 w-2.5" />K
              </span>
              <button
                type="button"
                aria-label="Close command palette"
                onClick={onClose}
                className="rounded p-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="max-h-80 overflow-y-auto py-1" role="listbox">
              {filtered.length === 0 ? (
                <div className="px-4 py-6 text-center text-xs text-[var(--text-secondary)]">
                  No matching scientific workstation commands.
                </div>
              ) : (
                filtered.map((cmd, idx) => {
                  const isActive = idx === activeIndex;
                  return (
                    <button
                      key={cmd.id}
                      type="button"
                      role="option"
                      aria-selected={isActive}
                      aria-disabled={cmd.disabled ? "true" : undefined}
                      onMouseEnter={() => setActiveIndex(idx)}
                      onClick={() => execute(cmd)}
                      className={`flex w-full items-center justify-between gap-3 px-3.5 py-2 text-left text-xs transition-colors ${
                        cmd.disabled
                          ? "cursor-not-allowed opacity-55"
                          : isActive
                            ? "bg-[var(--accent-primary)]/16 text-[var(--text-primary)]"
                            : "hover:bg-[var(--bg-elevated)]"
                      }`}
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="font-mono-tech text-[10px] uppercase text-[var(--accent-primary)]">
                            {cmd.category}
                          </span>
                          <span className="font-medium">{cmd.label}</span>
                          {cmd.disabled && <Lock className="h-3 w-3 text-[var(--status-amber-text)]" />}
                        </div>
                        {cmd.disabled && cmd.disabledReason && (
                          <p className="mt-0.5 text-[10px] text-[var(--status-amber-text)]">
                            Unavailable: {cmd.disabledReason}
                          </p>
                        )}
                      </div>
                      {cmd.shortcut && (
                        <kbd className="shrink-0 rounded-[3px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-1.5 py-0.5 font-mono-tech text-[10px] text-[var(--text-secondary)]">
                          {cmd.shortcut}
                        </kbd>
                      )}
                    </button>
                  );
                })
              )}
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
