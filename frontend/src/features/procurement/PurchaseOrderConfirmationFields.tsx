import styles from "./PurchaseOrderLines.module.css";
import { FormField } from "../../components/FormField";
import { timeZoneLabel } from "../../utils/format";

export interface ConfirmationLine {
  line_id: number;
  name: string;
  warehouse: string;
  zone: string;
  qty: string;
  date: string;
}

interface Props {
  line: ConfirmationLine;
  onChange: (patch: Partial<Pick<ConfirmationLine, "qty" | "date">>) => void;
}

export function PurchaseOrderConfirmationFields({ line, onChange }: Props) {
  const id = "confirm-" + line.line_id;
  return (
    <fieldset className={styles.line}>
      <legend>
        {line.name} · {line.warehouse}
      </legend>
      <FormField label="Confirmed Quantity" id={id + "-qty"}>
        <input
          id={id + "-qty"}
          inputMode="numeric"
          value={line.qty}
          onChange={(event) => onChange({ qty: event.target.value })}
          required
        />
      </FormField>
      <FormField
        label={`Expected Arrival Date (12:00 ${timeZoneLabel(line.zone)})`}
        id={id + "-eta"}
      >
        <input
          id={id + "-eta"}
          type="date"
          value={line.date}
          onChange={(event) => onChange({ date: event.target.value })}
          required
        />
      </FormField>
    </fieldset>
  );
}
