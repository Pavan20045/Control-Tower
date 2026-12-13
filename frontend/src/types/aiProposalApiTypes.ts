export type ProposalStatus = "PENDING" | "APPLIED" | "REJECTED";

export interface AiProposalAction {
  type: string;
  receipt_code?: string | null;
  order_number?: string | null;
  sku_code?: string | null;
  location_code?: string | null;
  days?: number | null;
  date?: string | null;
  confidence: number;
  explanation: string;
  applicable: boolean;
  reason_unapplicable: string | null;
}

export interface AiProposalPreviewItem {
  line_id: number;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
}

export interface AiProposal {
  id: number;
  interaction_id: number;
  status: ProposalStatus;
  actions: AiProposalAction[];
  selected_indices: number[];
  entity_versions: Record<string, number>;
  preview: AiProposalPreviewItem[];
  preview_hash?: string;
  created_by: string;
  created_at: string;
  decided_by: string | null;
  decided_at: string | null;
}
