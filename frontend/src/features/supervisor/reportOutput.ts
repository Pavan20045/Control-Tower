import { REPORT_TITLE, type ReportSection } from "./warehouseReportSections";

function toText(metadata: string[], notice: string | null, sections: ReportSection[]) {
  return [
    REPORT_TITLE,
    ...metadata,
    notice,
    "Advisory only. No operational actions were applied.",
    ...sections.flatMap(({ title, entries }) => [
      "",
      title,
      ...entries.flatMap((entry) => [
        entry.title,
        ...entry.lines,
        ...(entry.links?.map(
          (link) => `${link.label}: ${new URL(link.path, window.location.origin)}`,
        ) ?? []),
      ]),
    ]),
  ]
    .filter((line) => line !== undefined && line !== null)
    .join("\n");
}

export async function copyWarehouseReport(
  metadata: string[],
  notice: string | null,
  sections: ReportSection[],
) {
  try {
    await navigator.clipboard.writeText(toText(metadata, notice, sections));
    return "Report copied.";
  } catch {
    return "Could not copy automatically. Open View Full Report to select the text, or use Download PDF.";
  }
}

export function printWarehouseReport() {
  if (typeof window.print !== "function") return "Printing is unavailable in this browser.";
  const oldTitle = document.title;
  document.title = "DeepFabric - " + REPORT_TITLE;
  try {
    window.print();
    return "To save as a PDF, choose Save as PDF in the print dialog.";
  } finally {
    document.title = oldTitle;
  }
}
