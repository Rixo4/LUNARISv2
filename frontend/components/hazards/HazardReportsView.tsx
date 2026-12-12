"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import { Download, ExternalLink, FileCode2, FileText, Printer, ShieldCheck } from "lucide-react";
import { Button, PanelCard, SectionHeader } from "@/components/ui/Primitives";
import type { HazardReportBundle } from "@/types/lunaris";
import { shortHash } from "@/lib/utilities/format";

export function HazardReportsView({
  report,
  isBackendBacked,
  isLoading,
}: {
  report: HazardReportBundle;
  isBackendBacked: boolean;
  isLoading: boolean;
}) {
  const sections = report.report_json.sections;
  const prov = report.report_json.provenance;
  const [selectedSectionId, setSelectedSectionId] = useState<string>(sections[0]?.id ?? "executive_assessment");
  const [showRawMarkdown, setShowRawMarkdown] = useState(false);

  const activeSection = useMemo(
    () => sections.find((s) => s.id === selectedSectionId) ?? sections[0],
    [sections, selectedSectionId]
  );

  const downloadBlob = (content: string, filename: string, mime: string) => {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-4">
      {/* Header & Actions */}
      <PanelCard>
        <SectionHeader
          title="Scientific Hazard Assessment Report (11 Sections)"
          subtitle={
            isLoading
              ? "Synchronizing server-verified report…"
              : `${isBackendBacked ? `Backend SHA-256: ${shortHash(report.report_sha256, 16)}` : "Client-synthesized live preview"} · Analysis ${report.analysis_id}`
          }
          action={
            <div className="flex flex-wrap items-center gap-1.5">
              <Button
                size="xs"
                variant="secondary"
                onClick={() => setShowRawMarkdown((v) => !v)}
              >
                <FileCode2 className="h-3 w-3" />
                {showRawMarkdown ? "Formatted Reader" : "Markdown Source"}
              </Button>
              <Button
                size="xs"
                variant="secondary"
                onClick={() =>
                  downloadBlob(
                    report.report_markdown,
                    `lunaris_hazard_report_${report.analysis_id}.md`,
                    "text/markdown"
                  )
                }
              >
                <Download className="h-3 w-3" />
                Download .md
              </Button>
              <Button
                size="xs"
                variant="secondary"
                onClick={() =>
                  downloadBlob(
                    JSON.stringify(report.report_json, null, 2),
                    `lunaris_hazard_report_${report.analysis_id}.json`,
                    "application/json"
                  )
                }
              >
                <Download className="h-3 w-3" />
                Download .json
              </Button>
              <Button size="xs" variant="ghost" onClick={() => window.print()}>
                <Printer className="h-3 w-3" />
                Print
              </Button>
              <Link href="/reports">
                <Button size="xs" variant="primary">
                  Export ZIP
                  <ExternalLink className="h-3 w-3" />
                </Button>
              </Link>
            </div>
          }
        />

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-subtle)] bg-[var(--bg-well)] px-4 py-2 font-mono-tech text-[11px] text-[var(--text-secondary)]">
          <span>
            Revision: <strong className="text-[var(--text-primary)]">{String(prov.revision_id ?? "—")}</strong> · Hazard:{" "}
            <strong className="text-[var(--text-primary)]">h{String(prov.hazard_version ?? 1)}</strong> · Boulders:{" "}
            <strong className="text-[var(--text-primary)]">{String(prov.total_boulders ?? 0)}</strong> · Heights Valid:{" "}
            <strong className="text-[var(--status-amber-text)]">
              {String(prov.height_measurements_valid ?? 0)} (null preserved)
            </strong>
          </span>
          <span className="inline-flex items-center gap-1 text-[var(--status-amber-text)]">
            <ShieldCheck className="h-3.5 w-3.5" />
            Flight Certified: false · Combined Safety Score: null
          </span>
        </div>
      </PanelCard>

      {showRawMarkdown ? (
        <PanelCard>
          <SectionHeader title="Markdown Source" subtitle="Complete 11-section traceable output" />
          <pre className="max-h-[680px] overflow-auto bg-[var(--bg-well)] p-4 font-mono-tech text-[11px] leading-relaxed text-[var(--text-primary)]">
            {report.report_markdown}
          </pre>
        </PanelCard>
      ) : (
        <div className="grid gap-4 lg:grid-cols-12">
          {/* Left Sticky Table of Contents */}
          <div className="lg:col-span-4">
            <PanelCard>
              <SectionHeader title="Report Sections" subtitle="Navigate all 11 scientific sections" />
              <nav aria-label="Hazard report sections" className="divide-y divide-[var(--border-subtle)]/50">
                {sections.map((sec) => {
                  const selected = activeSection?.id === sec.id;
                  return (
                    <button
                      key={sec.id}
                      type="button"
                      onClick={() => {
                        setSelectedSectionId(sec.id);
                        document.getElementById(`report-sec-${sec.id}`)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
                      }}
                      className={`flex w-full items-center gap-2.5 px-3.5 py-2 text-left text-xs transition-colors ${
                        selected
                          ? "border-l-2 border-l-[var(--accent-primary)] bg-[var(--accent-primary)]/10 font-semibold text-[var(--text-primary)]"
                          : "text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                      }`}
                    >
                      <span className="font-mono-tech text-[11px] text-[var(--text-muted)]">
                        {String(sec.number).padStart(2, "0")}
                      </span>
                      <span className="truncate">{sec.title}</span>
                    </button>
                  );
                })}
              </nav>
            </PanelCard>
          </div>

          {/* Right Continuous Full Report Body */}
          <div className="space-y-4 lg:col-span-8">
            {sections.map((sec) => (
              <PanelCard key={sec.id}>
                <div id={`report-sec-${sec.id}`}>
                  <SectionHeader
                    title={`${sec.number}. ${sec.title}`}
                    action={<FileText className="h-3.5 w-3.5 text-[var(--accent-primary)]" />}
                  />
                  <div className="space-y-3 p-4 text-xs">
                    {sec.paragraphs.map((p, idx) => (
                      <p key={idx} className="leading-relaxed text-[var(--text-primary)]">
                        {p}
                      </p>
                    ))}
                    {sec.bullets && sec.bullets.length > 0 && (
                      <ul className="space-y-1.5 rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-3 text-[11px] text-[var(--text-secondary)]">
                        {sec.bullets.map((b, idx) => (
                          <li key={idx} className="leading-relaxed">
                            • {b}
                          </li>
                        ))}
                      </ul>
                    )}
                    {sec.table && sec.table.rows.length > 0 && (
                      <div className="overflow-x-auto rounded-[4px] border border-[var(--border-subtle)]">
                        <table className="w-full border-collapse text-left text-[11px]">
                          <thead className="bg-[var(--bg-well)] text-[var(--text-secondary)]">
                            <tr>
                              {sec.table.headers.map((h) => (
                                <th key={h} className="border-b border-[var(--border-subtle)] px-2.5 py-1.5 font-semibold">
                                  {h}
                                </th>
                              ))}
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[var(--border-subtle)]/50">
                            {sec.table.rows.map((row, rIdx) => (
                              <tr key={rIdx} className="hover:bg-[var(--bg-hover)]/40">
                                {row.map((cell, cIdx) => (
                                  <td key={cIdx} className="px-2.5 py-1.5 font-mono-tech text-[var(--text-primary)]">
                                    {cell}
                                  </td>
                                ))}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                </div>
              </PanelCard>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
