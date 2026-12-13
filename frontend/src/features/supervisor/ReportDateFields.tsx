import { FormField } from "../../components/FormField";

export function ReportDateFields({
  from,
  to,
  setFrom,
  setTo,
}: {
  from: string;
  to: string;
  setFrom: (value: string) => void;
  setTo: (value: string) => void;
}) {
  return (
    <>
      <FormField id="report-from" label="Report start date (IST)">
        <input
          id="report-from"
          type="date"
          value={from}
          onChange={(event) => setFrom(event.target.value)}
        />
      </FormField>
      <FormField id="report-to" label="Report end date (IST)">
        <input
          id="report-to"
          type="date"
          value={to}
          min={from || undefined}
          onChange={(event) => setTo(event.target.value)}
        />
      </FormField>
    </>
  );
}
