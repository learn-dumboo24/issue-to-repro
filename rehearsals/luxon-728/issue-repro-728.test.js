/* global test expect */

import { Interval, Settings } from "../../src/luxon";

test("Interval.fromISO parses <start>/<duration> when throwOnInvalid is true", () => {
  Settings.throwOnInvalid = true;
  try {
    const interval = Interval.fromISO("2020-06-22T17:30:00.000+02:00/PT5H30M");
    expect(interval.isValid).toBe(true);
    expect(interval.start.toMillis()).toBe(Date.UTC(2020, 5, 22, 15, 30));
    expect(interval.end.toMillis()).toBe(Date.UTC(2020, 5, 22, 21, 0));
  } finally {
    Settings.throwOnInvalid = false;
  }
});
