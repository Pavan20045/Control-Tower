import { orderDetailPath } from "../features/orders/orderPaths";
import { useReviewerSignIn } from "../features/auth/ReviewerAccess";
import { useState } from "react";
import { useSelector } from "react-redux";
import { Link, useSearchParams } from "react-router-dom";
import { DataTable, type Column } from "../components/DataTable";
import { FilterBar } from "../components/FilterBar";
import { FormField } from "../components/FormField";
import { Select } from "../components/Select";
import { StatusText } from "../components/StatusText";
import { ViewState } from "../components/ViewState";
import { selectIsGuest, selectIsPlanner } from "../features/auth/authSlice";
import { ExpediteReceiptDialog } from "../features/exceptions/ExpediteReceiptDialog";
import { ExplainExceptionDialog } from "../features/exceptions/ExplainExceptionDialog";
import { SplitShipmentDialog } from "../features/exceptions/SplitShipmentDialog";
import {
  useGetExceptionsQuery,
  useGetExceptionSummaryMutation,
} from "../features/exceptions/exceptionsApi";
import { OverrideDateDialog } from "../features/orders/OverrideDateDialog";
import { ReassignDialog } from "../features/orders/ReassignDialog";
import { useIdempotentKey } from "../hooks/useIdempotentMutation";
import type { ExceptionItem, ExceptionSummary, ExceptionType, Priority } from "../types/api";
import { parseApiError } from "../utils/errors";
import { formatDateTime, formatNumber } from "../utils/format";
import styles from "./ExceptionsPage.module.css";

export function ExceptionsPage() {
  const [sp, setSp] = useSearchParams();
  const isPlanner = useSelector(selectIsPlanner);
  const isGuest = useSelector(selectIsGuest);
  const signIn = useReviewerSignIn();
  const status = (sp.get("status") ?? "open") as "open" | "resolved" | "all";
  const type = (sp.get("type") ?? "") as ExceptionType | "";
  const priority = (sp.get("priority") ?? "") as Priority | "";
  const requestedId = Number(sp.get("exception_id"));
  const exceptionId =
    Number.isSafeInteger(requestedId) && requestedId > 0 ? requestedId : undefined;
  const page = exceptionId ? 1 : Number(sp.get("page") ?? "1");

  const { data, isLoading, isError, error, refetch } = useGetExceptionsQuery({
    status,
    type: type || undefined,
    priority: priority || undefined,
    exception_id: exceptionId,
    page,
    page_size: 20,
  });

  const [expediteTarget, setExpediteTarget] = useState<ExceptionItem | null>(null);
  const [reassignTarget, setReassignTarget] = useState<ExceptionItem | null>(null);
  const [overrideTarget, setOverrideTarget] = useState<ExceptionItem | null>(null);
  const [splitOrderId, setSplitOrderId] = useState<number | null>(null);
  const [openMenuId, setOpenMenuId] = useState<number | null>(null);

  const [getSummary, { isLoading: summarizing }] = useGetExceptionSummaryMutation();
  const { getKey, renewKey } = useIdempotentKey();
  const [explainOpen, setExplainOpen] = useState(false);
  const [summaryData, setSummaryData] = useState<ExceptionSummary | null>(null);
  const [summaryErr, setSummaryErr] = useState<string | null>(null);

  const setParam = (key: string, val: string) => {
    const next = new URLSearchParams(sp);
    if (val) next.set(key, val);
    else next.delete(key);
    if (key !== "page") next.set("page", "1");
    setSp(next);
  };

  const handleExplain = async (orderId: number) => {
    if (isGuest) {
      signIn();
      return;
    }
    setExplainOpen(true);
    setSummaryData(null);
    setSummaryErr(null);
    try {
      const res = await getSummary({ orderId, idempotencyKey: getKey() }).unwrap();
      renewKey();
      setSummaryData(res);
    } catch (err) {
      setSummaryErr(parseApiError(err).message);
    }
  };

  const columns: Column<ExceptionItem>[] = [
    {
      key: "order",
      header: "Order #",
      render: (e) => <Link to={orderDetailPath(e.order_number)}>{e.order_number}</Link>,
    },
    { key: "customer", header: "Customer", render: (e) => e.customer_name },
    { key: "sku", header: "SKU", render: (e) => e.sku_code },
    { key: "type", header: "Type", render: (e) => e.type },
    { key: "sev", header: "Severity", render: (e) => <StatusText value={e.severity} /> },
    { key: "risk", header: "Risk", align: "end", render: (e) => formatNumber(e.risk_score) },
    { key: "msg", header: "Message", render: (e) => e.message },
    { key: "det", header: "First Detected", render: (e) => formatDateTime(e.first_detected_at) },
    {
      key: "actions",
      header: "Actions",
      render: (e) => (
        <div className={styles.actionGroup}>
          <button
            type="button"
            className={styles.explainBtn}
            onClick={() => handleExplain(e.order_id)}
          >
            ✦ Explain
          </button>
          <Link to={orderDetailPath(e.order_number)}>View Order</Link>
          {isPlanner && e.resolved_at === null && (
            <div className={styles.menuWrap}>
              <button
                type="button"
                onClick={() => setOpenMenuId(openMenuId === e.id ? null : e.id)}
              >
                Actions ▾
              </button>
              {openMenuId === e.id && (
                <div className={styles.menu} onClick={() => setOpenMenuId(null)}>
                  <button
                    type="button"
                    className={styles.menuItem}
                    onClick={() => setExpediteTarget(e)}
                  >
                    Expedite Receipt
                  </button>
                  <button
                    type="button"
                    className={styles.menuItem}
                    onClick={() => setReassignTarget(e)}
                  >
                    Reassign Location
                  </button>
                  <button
                    type="button"
                    className={styles.menuItem}
                    onClick={() => setOverrideTarget(e)}
                  >
                    Override Promise Date
                  </button>
                  <button
                    type="button"
                    className={styles.menuItem}
                    onClick={() => setSplitOrderId(e.order_id)}
                  >
                    Split Shipment
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      ),
    },
  ];

  const rows = data ?? [];
  const openCount = rows.filter((r) => r.resolved_at === null).length;
  const highCritCount = rows.filter(
    (r) => r.severity === "HIGH" || r.severity === "CRITICAL",
  ).length;
  const backorderCount = rows.filter((r) => r.type === "BACKORDER").length;
  const latePromiseCount = rows.filter((r) => r.type === "LATE_PROMISE").length;

  return (
    <div className={styles.page}>
      <div className={styles.hero}>
        <div className={styles.eyebrow}>FULFILLMENT INTELLIGENCE</div>
        <h1 className={styles.title}>Exceptions Queue</h1>
        <p className={styles.subtitle}>
          Monitor fulfillment risks, investigate disruptions and resolve operational exceptions.
        </p>
      </div>
      {exceptionId && (
        <p>
          Showing exception #{exceptionId}. <Link to="/exceptions">Return to the full queue</Link>
        </p>
      )}
      <p>Counts reflect only this page and the current filters.</p>
      <div className={styles.kpiGrid}>
        <div className={styles.kpiCard}>
          <div className={styles.kpiLabel}>Open exceptions</div>
          <div className={styles.kpiVal}>{openCount}</div>
        </div>
        <div className={styles.kpiCard}>
          <div className={styles.kpiLabel}>High / Critical</div>
          <div className={styles.kpiVal}>{highCritCount}</div>
        </div>
        <div className={styles.kpiCard}>
          <div className={styles.kpiLabel}>Backorder exceptions</div>
          <div className={styles.kpiVal}>{backorderCount}</div>
        </div>
        <div className={styles.kpiCard}>
          <div className={styles.kpiLabel}>Late promises</div>
          <div className={styles.kpiVal}>{latePromiseCount}</div>
        </div>
      </div>
      <FilterBar>
        <FormField id="ex-status" label="Status">
          <Select
            id="ex-status"
            value={status}
            onChange={(val) => setParam("status", val)}
            options={[
              { value: "open", label: "Open" },
              { value: "resolved", label: "Resolved" },
              { value: "all", label: "All" },
            ]}
          />
        </FormField>
        <FormField id="ex-type" label="Type">
          <Select
            id="ex-type"
            value={type}
            onChange={(val) => setParam("type", val)}
            options={[
              { value: "", label: "All" },
              { value: "LATE_PROMISE", label: "Late Promise" },
              { value: "BACKORDER", label: "Backorder" },
              { value: "DELAYED_RECEIPT", label: "Delayed Receipt" },
              { value: "CANCELED_RECEIPT", label: "Canceled Receipt" },
              { value: "HIGH_PRIORITY_SHORTAGE", label: "High Priority Shortage" },
            ]}
          />
        </FormField>
        <FormField id="ex-prio" label="Priority">
          <Select
            id="ex-prio"
            value={priority}
            onChange={(val) => setParam("priority", val)}
            options={[
              { value: "", label: "All" },
              { value: "HIGH", label: "High" },
              { value: "MED", label: "Medium" },
              { value: "LOW", label: "Low" },
            ]}
          />
        </FormField>
      </FilterBar>

      {isLoading && <ViewState state={{ status: "loading", label: "Loading exceptions..." }} />}
      {isError && (
        <ViewState
          state={{ status: "error", message: parseApiError(error).message, onRetry: refetch }}
        />
      )}
      {!isLoading && !isError && data && data.length === 0 && (
        <ViewState state={{ status: "empty", title: "No exceptions found" }} />
      )}
      {!isLoading && !isError && data && data.length > 0 && (
        <ViewState
          state={{
            status: "ready",
            children: (
              <>
                <DataTable rows={data} columns={columns} getRowKey={(e) => e.id} />
                <div style={{ display: "flex", gap: "0.5rem", marginBlockStart: "0.75rem" }}>
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => setParam("page", String(page - 1))}
                  >
                    Previous
                  </button>
                  <span>Page {page}</span>
                  <button
                    type="button"
                    disabled={data.length < 20}
                    onClick={() => setParam("page", String(page + 1))}
                  >
                    Next
                  </button>
                </div>
              </>
            ),
          }}
        />
      )}

      {expediteTarget && (
        <ExpediteReceiptDialog
          open
          orderId={expediteTarget.order_id}
          lineId={expediteTarget.line_id}
          onClose={() => setExpediteTarget(null)}
        />
      )}
      {reassignTarget && (
        <ReassignDialog
          open
          orderId={reassignTarget.order_id}
          orderVersion={1}
          lineId={reassignTarget.line_id}
          onClose={() => setReassignTarget(null)}
        />
      )}
      {overrideTarget && (
        <OverrideDateDialog
          open
          orderId={overrideTarget.order_id}
          orderVersion={1}
          lineId={overrideTarget.line_id}
          onClose={() => setOverrideTarget(null)}
        />
      )}
      {splitOrderId !== null && (
        <SplitShipmentDialog open orderId={splitOrderId} onClose={() => setSplitOrderId(null)} />
      )}
      <ExplainExceptionDialog
        open={explainOpen}
        summary={summaryData}
        isLoading={summarizing}
        error={summaryErr}
        isPlanner={isPlanner}
        onSelectAction={(rec) => {
          const orderNum = summaryData?.header?.order_number;
          const match = orderNum ? rows.find((r) => r.order_number === orderNum) : undefined;
          const orderId = match?.order_id;
          setExplainOpen(false);
          if (!orderId) return;
          if (rec.action_type === "SPLIT_SHIPMENT") {
            setSplitOrderId(orderId);
          } else if (rec.action_type === "REASSIGN_LOCATION" && match) {
            setReassignTarget(match);
          } else if (rec.action_type === "EXPEDITE_RECEIPT" && match) {
            setExpediteTarget(match);
          } else if (rec.action_type === "OVERRIDE_PROMISED_DATE" && match) {
            setOverrideTarget(match);
          }
        }}
        onClose={() => setExplainOpen(false)}
      />
    </div>
  );
}
