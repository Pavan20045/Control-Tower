import { formatDateOnly, formatDateTime } from "../../utils/format";
import { statusLabel } from "./chartUtils";
import type { LocationOption, WarehouseReport } from "./supervisorApi";

export function describeReport(report: WarehouseReport, location?: LocationOption) {
  return [
    `Scope: ${location ? `${location.name} (${location.code})` : "All warehouses"}`,
    `Period: ${statusLabel(report.period)} · ${formatDateOnly(report.date_from)} – ${formatDateOnly(report.date_to)} (inclusive, IST)`,
    `Generated: ${formatDateTime(report.generated_at)}`,
    `Data snapshot: ${formatDateTime(report.snapshot.generated_at)}`,
    report.source === "gemini" || report.source === "openai"
      ? `Interpretation source: Live ${report.source === "gemini" ? "Gemini" : "OpenAI"}${report.model ? " (" + report.model + ")" : ""}`
      : report.source === "mock"
        ? "Interpretation source: Deterministic mock (not live AI)"
        : "Interpretation source: Deterministic rules (not live AI)",
  ];
}
