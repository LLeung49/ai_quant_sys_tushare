/** Use observed trading dates to avoid connecting across missing snapshots. */
export function trajectoryDates(tradeDates: string[] | undefined, start: string, end: string, window: number): string[] {
  if (!start || !end) return [];
  if (!tradeDates) return [end];
  return [...new Set(tradeDates)].filter(day=>day>=start&&day<=end).sort().slice(-window);
}
