const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export interface Inventory {
  readonly school_id: string;
  readonly item_id: string;
  readonly quantity: number;
}

export type Demand = Inventory;

export interface SupplierOffer {
  readonly supplier_id: string;
  readonly item_id: string;
  readonly unit_cost: number;
  readonly max_quantity: number;
}

export interface Transfer {
  readonly from_school_id: string;
  readonly to_school_id: string;
  readonly item_id: string;
  readonly quantity: number;
}

export interface Purchase {
  readonly school_id: string;
  readonly item_id: string;
  readonly supplier_id: string;
  readonly quantity: number;
}

export interface Plan {
  readonly transfers: readonly Transfer[];
  readonly purchases: readonly Purchase[];
  readonly unmet: readonly Demand[];
  readonly total_cost: number;
}

export interface PlanRequest {
  readonly inventories: readonly Inventory[];
  readonly demands: readonly Demand[];
  readonly offers?: readonly SupplierOffer[];
  readonly transfer_unit_cost?: number;
  readonly unmet_penalty?: number;
  readonly budget?: number | null;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, init);
  if (!response.ok) {
    throw new Error(`Request to ${path} failed with status ${response.status}`);
  }
  return (await response.json()) as T;
}

export function getHealth(): Promise<{ status: string }> {
  return request("/health");
}

export function createPlan(body: PlanRequest): Promise<Plan> {
  return request("/plan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}
