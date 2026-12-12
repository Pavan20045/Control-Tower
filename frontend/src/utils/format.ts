const dateFormatter = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
  timeZone: "UTC",
});

const dateTimeFormatter = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

const numberFormatter = new Intl.NumberFormat("en-US");
const pluralRules = new Intl.PluralRules("en-US");

/** Format a YYYY-MM-DD DATE string without timezone shift. */
export function formatDateOnly(isoDate: string | null | undefined): string {
  if (!isoDate) return "—";
  const [y, m, d] = isoDate.split("-").map(Number);
  if (!y || !m || !d) return isoDate;
  return dateFormatter.format(new Date(Date.UTC(y, m - 1, d)));
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const normalized = iso.endsWith("Z") ? iso : `${iso}Z`;
  return dateTimeFormatter.format(new Date(normalized));
}

export function formatNumber(n: number): string {
  return numberFormatter.format(n);
}

export function formatPlural(count: number, singular: string, plural: string): string {
  const form = pluralRules.select(count);
  return `${formatNumber(count)} ${form === "one" ? singular : plural}`;
}

const ENUM_LABELS: Record<string, string> = {
  HIGH: "High",
  MED: "Medium",
  LOW: "Low",
  DRAFT: "Draft",
  CONFIRMED: "Confirmed",
  FULFILLING: "Fulfilling",
  PARTIALLY_SHIPPED: "Partially Shipped",
  SHIPPED: "Shipped",
  CANCELED: "Canceled",
  PLANNED: "Planned",
  IN_TRANSIT: "In Transit",
  RECEIVED: "Received",
  LATE_PROMISE: "Late Promise",
  BACKORDER: "Backorder",
  DELAYED_RECEIPT: "Delayed Receipt",
  CANCELED_RECEIPT: "Canceled Receipt",
  HIGH_PRIORITY_SHORTAGE: "High Priority Shortage",
  DELAY_RECEIPT: "Delay Receipt",
  EXPEDITE_RECEIPT: "Expedite Receipt",
  REASSIGN_LOCATION: "Reassign Location",
  OVERRIDE_PROMISED_DATE: "Override Promised Date",
  SPLIT_SHIPMENT: "Split Shipment",
  NOT_APPLICABLE: "Not Applicable",
};

export function formatEnumLabel(value: string): string {
  if (ENUM_LABELS[value]) return ENUM_LABELS[value];
  return value
    .toLowerCase()
    .split("_")
    .map((w) => (w ? w[0].toUpperCase() + w.slice(1) : ""))
    .join(" ");
}

const FALLBACK_TZS = [
  "America/New_York",
  "America/Chicago",
  "America/Los_Angeles",
  "Europe/London",
  "Asia/Kolkata",
  "UTC",
];

export function getTimezoneOptions(): { value: string; label: string }[] {
  const intlAny = Intl as unknown as { supportedValuesOf?: (k: string) => string[] };
  const zones =
    typeof intlAny.supportedValuesOf === "function"
      ? intlAny.supportedValuesOf("timeZone")
      : FALLBACK_TZS;
  return zones.map((tz) => {
    const city = tz.split("/").pop()?.replace(/_/g, " ") ?? tz;
    return { value: tz, label: `${city} (${tz})` };
  });
}
