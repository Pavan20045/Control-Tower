const dateFormatter = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
  timeZone: "UTC",
});

export const BUSINESS_TIME_ZONE = "Asia/Kolkata";

const wallFormatters = new Map<string, Intl.DateTimeFormat>();

function wallFormatter(timeZone: string): Intl.DateTimeFormat {
  let formatter = wallFormatters.get(timeZone);
  if (!formatter) {
    formatter = new Intl.DateTimeFormat("en-GB", {
      timeZone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hourCycle: "h23",
    });
    wallFormatters.set(timeZone, formatter);
  }
  return formatter;
}

export function resolveTimeZone(timeZone?: string | null): string {
  if (!timeZone) return BUSINESS_TIME_ZONE;
  try {
    return wallFormatter(timeZone).resolvedOptions().timeZone === "Asia/Calcutta"
      ? BUSINESS_TIME_ZONE
      : timeZone;
  } catch {
    return BUSINESS_TIME_ZONE;
  }
}

export function timeZoneLabel(timeZone: string): string {
  return resolveTimeZone(timeZone) === BUSINESS_TIME_ZONE ? "IST" : timeZone;
}

/** The API can send either legacy naive UTC or ISO with an explicit offset. */
export function parseApiInstant(iso: string): Date | null {
  const value = iso.trim().replace(" ", "T");
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(value)) return null;
  const parsed = new Date(/(?:Z|[+-]\d{2}:?\d{2})$/i.test(value) ? value : value + "Z");
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

function wallTimestamp(date: Date, timeZone: string): string {
  const parts: Record<string, string> = Object.fromEntries(
    wallFormatter(timeZone)
      .formatToParts(date)
      .map(({ type, value }) => [type, value]),
  );
  return (
    [parts.year, parts.month, parts.day].join("-") +
    "T" +
    [parts.hour, parts.minute, parts.second].join(":")
  );
}

export function toDateTimeInput(
  iso: string | null | undefined,
  timeZone = BUSINESS_TIME_ZONE,
): string {
  const parsed = iso ? parseApiInstant(iso) : null;
  return parsed ? wallTimestamp(parsed, resolveTimeZone(timeZone)).slice(0, 16) : "";
}

/** Date of a real instant in the specified zone, not an ISO date-only parser. */
export function dateOfInstant(
  iso: string | null | undefined,
  timeZone = BUSINESS_TIME_ZONE,
): string {
  return toDateTimeInput(iso, timeZone).slice(0, 10);
}

export function todayInTimeZone(timeZone = BUSINESS_TIME_ZONE): string {
  return dateOfInstant(new Date().toISOString(), timeZone);
}

/** Convert a datetime-local wall time without consulting the browser's timezone. */
export function fromDateTimeInput(value: string, timeZone = BUSINESS_TIME_ZONE): string {
  const target = value.length === 16 ? value + ":00" : value;
  const utcGuess = new Date(target + "Z");
  if (
    !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$/.test(target) ||
    Number.isNaN(utcGuess.getTime()) ||
    utcGuess.toISOString().slice(0, 19) !== target
  )
    throw new Error("Enter a valid arrival date and time.");
  const zone = resolveTimeZone(timeZone);
  const day = 86_400_000;
  // Check offsets on each side as well so DST gaps and repeated hours are not guessed.
  const guesses = [utcGuess.getTime() - day, utcGuess.getTime(), utcGuess.getTime() + day];
  const epochs = new Set(
    guesses.flatMap((epoch) => {
      const offset = Date.parse(wallTimestamp(new Date(epoch), zone) + "Z") - epoch;
      const adjusted = utcGuess.getTime() - offset;
      return wallTimestamp(new Date(adjusted), zone) === target ? [adjusted] : [];
    }),
  );
  if (epochs.size !== 1) {
    throw new Error(
      "Choose a different arrival time: this time is ambiguous or does not exist in the location's timezone.",
    );
  }
  return new Date([...epochs][0]).toISOString();
}

const numberFormatter = new Intl.NumberFormat("en-US");
const pluralRules = new Intl.PluralRules("en-US");

/** Format a YYYY-MM-DD DATE string without timezone shift. */
export function formatDateOnly(isoDate: string | null | undefined): string {
  if (!isoDate) return "—";
  const [y, m, d] = isoDate.split("-").map(Number);
  if (!y || !m || !d) return isoDate;
  return dateFormatter.format(new Date(Date.UTC(y, m - 1, d)));
}

const displayFormatters = new Map<string, Intl.DateTimeFormat>();

export function formatDateTime(
  iso: string | null | undefined,
  timeZone = BUSINESS_TIME_ZONE,
): string {
  const d = iso ? parseApiInstant(iso) : null;
  if (!d) return "-";
  const z = resolveTimeZone(timeZone);
  let formatter = displayFormatters.get(z);
  if (!formatter) {
    formatter = new Intl.DateTimeFormat("en-US", {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      timeZone: z,
    });
    displayFormatters.set(z, formatter);
  }
  const formatted = formatter.format(d);
  return z === BUSINESS_TIME_ZONE ? formatted + " IST" : formatted + " (" + z + ")";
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
  // Some ICU releases still list Asia/Calcutta rather than the application’s canonical name.
  const canonicalZones = new Set([
    BUSINESS_TIME_ZONE,
    ...zones.map((tz) => (tz === "Asia/Calcutta" ? BUSINESS_TIME_ZONE : tz)),
    "UTC",
  ]);
  return [...canonicalZones].sort().map((tz) => {
    const city = tz.split("/").pop()?.replace(/_/g, " ") ?? tz;
    return { value: tz, label: `${city} (${tz})` };
  });
}
