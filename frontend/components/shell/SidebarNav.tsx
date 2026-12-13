"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ChevronDown, ChevronRight, Moon, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { PRIMARY_NAV_ITEMS } from "@/components/shell/navConfig";
import { useHealthQuery } from "@/hooks/useLunarisQueries";
import { cn } from "@/lib/utilities/cn";
import { useWorkspaceStore } from "@/stores/workspaceStore";

export function SidebarNav() {
  const pathname = usePathname();
  const router = useRouter();
  const { sidebarCompact, toggleSidebarCompact, experienceLevel } = useWorkspaceStore();
  const health = useHealthQuery();
  const [moonExpanded, setMoonExpanded] = useState(true);

  if (experienceLevel === "presentation") {
    return null;
  }

  const backendOk = health.data?.status === "ok" || health.data?.status === "healthy";

  return (
    <aside
      aria-label="Primary navigation"
      className={cn(
        "lunaris-shell-glass relative z-10 flex h-full shrink-0 flex-col justify-between border-r border-[var(--border-subtle)] transition-[width] duration-150 ease-out",
        sidebarCompact ? "w-16 px-2 py-2.5" : "w-56 px-2.5 py-3"
      )}
    >
      <div>
        <div
          className={cn(
            "flex items-center border-b border-[var(--border-subtle)] pb-2.5",
            sidebarCompact ? "justify-center" : "justify-between px-1"
          )}
        >
          <Link
            href="/?intro=1"
            onClick={(e) => {
              // Logo click replays the cinematic intro from t=0.
              e.preventDefault();
              if (pathname === "/") {
                window.dispatchEvent(new Event("lunaris:intro:replay"));
              } else {
                router.push("/?intro=1");
              }
            }}
            className="flex items-center gap-2 focus-visible:outline-none"
          >
            <div className="flex h-6 w-6 shrink-0 items-center justify-center rounded-[3px] border border-[var(--border-strong)] bg-[var(--bg-elevated)] text-[#58A6FF]">
              <Moon className="h-[13px] w-[13px]" />
            </div>
            {!sidebarCompact && (
              <div>
                <div className="font-display text-[12px] font-bold leading-tight tracking-wide text-[var(--text-primary)]">
                  LUNARIS
                </div>
                <div className="font-mono-tech text-[10px] uppercase leading-tight tracking-[0.08em] text-[var(--text-muted)]">
                  OBSIDIAN V3.1
                </div>
              </div>
            )}
          </Link>
          {!sidebarCompact && (
            <button
              type="button"
              onClick={toggleSidebarCompact}
              title="Collapse sidebar"
              aria-label="Collapse sidebar"
              className="rounded-[3px] p-1 text-[var(--text-muted)] transition-colors duration-150 hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
            >
              <PanelLeftClose className="h-4 w-4" />
            </button>
          )}
        </div>

        {sidebarCompact && (
          <div className="mt-2 flex justify-center">
            <button
              type="button"
              onClick={toggleSidebarCompact}
              title="Expand sidebar"
              aria-label="Expand sidebar"
              className="rounded-[3px] p-1.5 text-[var(--text-muted)] transition-colors duration-150 hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
            >
              <PanelLeftOpen className="h-4 w-4" />
            </button>
          </div>
        )}

        <nav className="mt-2.5 flex flex-col gap-0.5">
          {PRIMARY_NAV_ITEMS.map((item) => {
            const hasChildren = Boolean(item.children?.length);
            const active = hasChildren
              ? pathname === item.href || pathname.startsWith(item.href + "/")
              : item.href === "/"
                ? pathname === "/"
                : pathname === item.href || pathname.startsWith(item.href + "/");
            const Icon = item.icon;

            if (hasChildren && !sidebarCompact) {
              return (
                <div key={item.id} className="flex flex-col gap-0.5">
                  <button
                    type="button"
                    onClick={() => setMoonExpanded((v) => !v)}
                    aria-expanded={moonExpanded}
                    title={item.description}
                    className={cn(
                      "flex min-h-[28px] items-center justify-between gap-2 rounded-[3px] border px-2.5 py-1.5 text-[12px] transition-colors duration-150",
                      active
                        ? "border-[var(--border-strong)] border-l-2 border-l-[#58A6FF] bg-[var(--bg-elevated)] font-semibold text-[var(--text-primary)]"
                        : "border-transparent font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                    )}
                  >
                    <span className="flex items-center gap-2.5 truncate">
                      <Icon
                        className={cn(
                          "h-4 w-4 shrink-0",
                          active ? "text-[#58A6FF]" : "text-[var(--text-muted)]"
                        )}
                      />
                      <span className="truncate">{item.label}</span>
                    </span>
                    {moonExpanded ? (
                      <ChevronDown className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" />
                    ) : (
                      <ChevronRight className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" />
                    )}
                  </button>
                  {moonExpanded && (
                    <div className="ml-4 flex flex-col gap-0.5 border-l border-[var(--border-subtle)] pl-2 py-0.5">
                      {item.children!.map((child) => {
                        const childActive = pathname === child.href;
                        const ChildIcon = child.icon;
                        return (
                          <Link
                            key={child.id}
                            href={child.href}
                            title={child.description}
                            aria-current={childActive ? "page" : undefined}
                            className={cn(
                              "flex min-h-[26px] items-center gap-2 rounded-[3px] border px-2 py-1 text-[11.5px] font-medium transition-colors duration-150",
                              childActive
                                ? "border-[var(--accent-primary)]/40 bg-[var(--accent-primary)]/12 text-[var(--accent-primary)]"
                                : "border-transparent text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                            )}
                          >
                            <ChildIcon className="h-3.5 w-3.5 shrink-0" />
                            <span className="truncate">{child.label}</span>
                          </Link>
                        );
                      })}
                    </div>
                  )}
                </div>
              );
            }

            return (
              <Link
                key={item.id}
                href={item.href}
                title={sidebarCompact ? `${item.label} — ${item.description}` : item.description}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex min-h-[28px] items-center gap-2.5 rounded-[3px] border py-1.5 text-[12px] transition-colors duration-150",
                  sidebarCompact ? "justify-center px-2" : "px-2.5",
                  active
                    ? "border-[var(--border-strong)] border-l-2 border-l-[#58A6FF] bg-[var(--bg-elevated)] font-semibold text-[var(--text-primary)]"
                    : "border-transparent font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                )}
              >
                <Icon
                  className={cn(
                    "h-4 w-4 shrink-0",
                    active ? "text-[#58A6FF]" : "text-[var(--text-muted)]"
                  )}
                />
                {!sidebarCompact && <span className="truncate">{item.label}</span>}
              </Link>
            );
          })}
        </nav>
      </div>

      {!sidebarCompact && (
        <div className="space-y-1.5 border-t border-[var(--border-subtle)] pt-2.5 text-[11px]">
          <div className="flex items-center justify-between text-[var(--text-secondary)]">
            <span>Backend</span>
            <span
              className={cn(
                "inline-flex items-center gap-1 rounded-[3px] border border-[var(--border-subtle)] bg-[var(--bg-slot-well)] px-1.5 py-0.5 font-mono-tech text-[10px]",
                backendOk ? "text-[var(--status-green-text)]" : "text-[var(--status-amber-text)]"
              )}
            >
              {backendOk && (
                <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent-live)] lunaris-live-pulse" />
              )}
              {health.isLoading ? "Checking..." : backendOk ? "Offline Ready" : "Connecting"}
            </span>
          </div>
          <div className="flex items-center justify-between text-[var(--text-secondary)]">
            <span>Gate G1</span>
            <span className="rounded-[3px] border border-[var(--border-subtle)] bg-[var(--bg-slot-well)] px-1.5 py-0.5 font-mono-tech text-[10px] text-[var(--status-amber-text)]">
              Provisional
            </span>
          </div>
          <Link
            href="/workspace"
            className="mt-1 block text-[10px] text-[var(--text-muted)] underline-offset-2 hover:text-[var(--text-secondary)] hover:underline"
          >
            Legacy Unified Workspace →
          </Link>
        </div>
      )}
    </aside>
  );
}
