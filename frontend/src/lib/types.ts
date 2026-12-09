export interface Summary {
  readonly units: number;
  readonly districts_served: number;
  readonly min_share_pct: number;
  readonly shipments: number;
}

export interface MethodResult {
  readonly summary: Summary;
  readonly by_district: Readonly<Record<string, number>>;
}

export interface Scenario {
  readonly supply: number;
  readonly fcfs: MethodResult;
  readonly engine: MethodResult;
}

export interface District {
  readonly id: string;
  readonly name: string;
  readonly city: string;
  readonly state: string;
  readonly demand: number;
  readonly first_request: string;
}

export interface DemoData {
  readonly lot: {
    readonly description: string;
    readonly location: string;
    readonly source: string;
    readonly real_units: number;
  };
  readonly device_type: string;
  readonly total_demand: number;
  readonly districts: readonly District[];
  readonly scenarios: readonly Scenario[];
}
