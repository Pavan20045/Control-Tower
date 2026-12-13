import { fromDateTimeInput } from "../../utils/format";

export function convertEta(
  value: string,
  timeZone: string,
  setError: (message: string) => void,
): string | null {
  try {
    return fromDateTimeInput(value, timeZone);
  } catch (err) {
    setError(err instanceof Error ? err.message : "Enter a valid arrival time.");
    return null;
  }
}
