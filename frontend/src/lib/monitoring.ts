// Student C will supply an agreed interface. No endpoint is assumed here.
export type Observation = {
  component: string;
  status: "up" | "down" | "unknown";
  checkedAt: string;
  detail: string;
};
export interface MonitoringAdapter {
  observe(signal: AbortSignal): Promise<Observation[]>;
}
export const unconfiguredMonitoring: MonitoringAdapter = {
  async observe() {
    return [];
  },
};
