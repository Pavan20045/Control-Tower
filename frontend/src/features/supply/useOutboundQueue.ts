import { useDeferredValue, useState } from "react";
import { useIdempotentKey } from "../../hooks/useIdempotentMutation";
import type { Priority } from "../../types/api";
import { parseApiError } from "../../utils/errors";
import { useReleaseOrderMutation } from "../orders/ordersApi";
import {
  type CommonOutboundFilters,
  type DispatchReadiness,
  type OutboundOrder,
  type ShipmentProgress,
  useGetOutboundQuery,
} from "./outboundApi";

export type OutboundFilterState = {
  search: string;
  sku: string;
  warehouse: string;
  priority: Priority | "";
  readiness: DispatchReadiness | "";
  progress: ShipmentProgress | "";
};

const EMPTY_FILTERS: OutboundFilterState = {
  search: "",
  sku: "",
  warehouse: "",
  priority: "",
  readiness: "",
  progress: "",
};

function queueArguments(
  search: string,
  { sku, warehouse, priority, progress }: OutboundFilterState,
): CommonOutboundFilters {
  return {
    q: search || undefined,
    sku_id: sku ? Number(sku) : undefined,
    location_id: warehouse ? Number(warehouse) : undefined,
    priority: priority || undefined,
    progress: progress || undefined,
  };
}

export function useOutboundQueue() {
  const [filterState, setFilterState] = useState(EMPTY_FILTERS);
  const [page, setPage] = useState(1);
  const deferredSearch = useDeferredValue(filterState.search.trim());
  const filters = queueArguments(deferredSearch, filterState);
  const queue = useGetOutboundQuery(
    { ...filters, readiness: filterState.readiness || undefined, page },
    { refetchOnMountOrArgChange: true },
  );
  const [announcement, setAnnouncement] = useState("");
  const [releaseError, setReleaseError] = useState("");
  const [release, { isLoading: releasing }] = useReleaseOrderMutation();
  const { getKey, renewKey } = useIdempotentKey();

  function changeFilter<Key extends keyof OutboundFilterState>(
    key: Key,
    value: OutboundFilterState[Key],
  ) {
    setFilterState((previous) => ({ ...previous, [key]: value }));
    setPage(1);
  }

  function clearFilters() {
    setFilterState(EMPTY_FILTERS);
    setPage(1);
  }

  async function releaseOrder(order: OutboundOrder) {
    setReleaseError("");
    setAnnouncement("");
    try {
      await release({ id: order.id, version: order.version, idempotencyKey: getKey() }).unwrap();
      renewKey();
      setAnnouncement(order.order_number + " released for fulfillment.");
    } catch (error) {
      const parsed = parseApiError(error);
      if (parsed.status === 409) {
        renewKey();
        queue.refetch();
      }
      setReleaseError(parsed.message);
    }
  }

  return {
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
  };
}
