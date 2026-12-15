import type { Dayjs } from "dayjs";
import dayjs from "dayjs";

/**
 * Returns the court holiday reason if the given date is a Sunday or Second Saturday
 * (when Karnataka / Bengaluru courts are closed), otherwise null.
 */
export function getCourtHolidayReason(dateInput: string | Dayjs): string | null {
  const d = typeof dateInput === "string" ? dayjs(dateInput) : dateInput;
  if (!d.isValid()) return null;
  if (d.day() === 0) {
    return "Sunday (Court Holiday)";
  }
  if (d.day() === 6 && d.date() >= 8 && d.date() <= 14) {
    return "Second Saturday (Court Holiday)";
  }
  return null;
}
