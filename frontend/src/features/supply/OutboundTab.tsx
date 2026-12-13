import { useRef, useState } from "react";
import { useSelector } from "react-redux";
import { ViewState } from "../../components/ViewState";
import { parseApiError } from "../../utils/errors";
import { formatNumber } from "../../utils/format";
import { selectIsGuest, selectIsPlanner } from "../auth/authSlice";
import { SplitShipmentDialog } from "../exceptions/SplitShipmentDialog";
import { OutboundPagination } from "./OutboundPagination";
import { OutboundShipmentHistory } from "./OutboundShipmentHistory";
import { OutboundOrdersTable } from "./OutboundOrdersTable";
import type { OutboundOrder } from "./outboundApi";
import { OutboundQueueFilters } from "./OutboundQueueFilters";
import type { OutboundActions, ShipmentDialogSelection } from "./OutboundOrderActions";
import { useOutboundQueue } from "./useOutboundQueue";
import styles from "./OutboundTab.module.css";

export function OutboundTab() {
  const isGuest = useSelector(selectIsGuest);
  const isPlanner = useSelector(selectIsPlanner);
  const [shipment, setShipment] = useState<ShipmentDialogSelection | null>(null);
  const [historyFor, setHistoryFor] = useState<Pick<OutboundOrder, "id" | "order_number"> | null>(
    null,
  );
  const historyHeading = useRef<HTMLHeadingElement>(null);
  const {
    filterState,
    changeFilter,
    clearFilters,
    filters,
    page,
    setPage,
    queue,
    announcement,
    releaseError,
    releaseOrder,
    releasing,
  } = useOutboundQueue();
  const summary = queue.currentData?.summary;

  function showHistory(order: OutboundOrder) {
    setHistoryFor(order);
    historyHeading.current?.focus();
  }

  const actions: OutboundActions = {
    isPlanner,
    releasing,
    releaseOrder: (order) => void releaseOrder(order),
    setShipment,
    showHistory,
  };

  return (
    <div className={styles.outbound}>
      <section aria-labelledby="outbound-orders-heading">
        <h2 id="outbound-orders-heading">Outbound orders</h2>
        <p className={styles.hint}>
          Ready quantities use allocated on-hand stock only. Shipment progress is tracked
          separately.
        </p>
        {summary && (
          <div className={styles.cards} aria-label="Outbound overview">
            {[
              ["Fully Ready for Dispatch", summary.ready_full],
              ["Partially Ready for Dispatch", summary.ready_partial],
              ["Partially Shipped Orders", summary.partially_shipped],
              ["Fully Shipped Orders", summary.shipped],
              ["Total Units Ready for Dispatch", summary.total_ready_qty],
            ].map(([label, value]) => (
              <div className={styles.card} key={label}>
                <span>{label}</span>
                <strong>{formatNumber(Number(value))}</strong>
              </div>
            ))}
          </div>
        )}
        {announcement && <p role="status">{announcement}</p>}
        {releaseError && <p role="alert">{releaseError}</p>}
        <OutboundQueueFilters value={filterState} onChange={changeFilter} onClear={clearFilters} />
        {queue.isError ? (
          <ViewState
            state={{
              status: "error",
              message: parseApiError(queue.error).message,
              onRetry: queue.refetch,
            }}
          />
        ) : !queue.currentData ? (
          <ViewState state={{ status: "loading", label: "Loading outbound orders…" }} />
        ) : queue.currentData.orders.length ? (
          <OutboundOrdersTable orders={queue.currentData.orders} actions={actions} />
        ) : (
          <ViewState
            state={{ status: "empty", title: "No outbound orders match these filters." }}
          />
        )}
        {queue.currentData &&
          (queue.currentData.total > queue.currentData.page_size || page > 1) && (
            <OutboundPagination
              label="Outbound orders pages"
              page={page}
              pageSize={queue.currentData.page_size}
              total={queue.currentData.total}
              onChange={setPage}
            />
          )}
      </section>
      <OutboundShipmentHistory
        filters={filters}
        order={historyFor}
        isGuest={isGuest}
        headingRef={historyHeading}
        clearOrder={() => setHistoryFor(null)}
      />
      {shipment && (
        <SplitShipmentDialog
          open
          orderId={shipment.id}
          mode={shipment.mode}
          onClose={() => setShipment(null)}
        />
      )}
    </div>
  );
}
