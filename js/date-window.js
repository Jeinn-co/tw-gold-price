// Date window of one chart: which dates are visible, how presets, zoom and pan move it, and what the window says
// (pressed preset, period summary). No DOM and no ECharts: the caller draws whatever `draw(range, final)` receives.

export const DAY = 86400000;
export const DAYS_PER_MONTH = 30.44;
export const PRESET_MONTHS = [60, 36, 12, 6, 3, 1];
const DEFAULT_MONTHS = 6;
const MIN_SPAN = 7 * DAY;
const TRANSITION_MS = 450;
const PRESET_TOLERANCE_DAYS = 3; // a window this close to a preset's length counts as that preset
const PRESET_SLACK_DAYS = 31; // a preset more than a month longer than the history shows nothing new

const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
const sameWindow = (a, b) => a.start === b.start && a.end === b.end;

export function recentWindow(data, months) {
  const end = data.at(-1).t;
  return { start: Math.max(data[0].t, end - months * DAYS_PER_MONTH * DAY), end };
}

// null when the window cannot move any further
export function zoomWindow(data, visible, factor, pivot) {
  const first = data[0].t, last = data.at(-1).t;
  const span = visible.end - visible.start;
  const total = last - first;
  const nextSpan = clamp(span * factor, Math.min(MIN_SPAN, total), total);
  const start = clamp(visible.start + (span - nextSpan) * pivot, first, last - nextSpan);
  return nextSpan !== span || start !== visible.start ? { start, end: start + nextSpan } : null;
}

export function panWindow(data, visible, fraction) {
  const span = visible.end - visible.start;
  const start = clamp(visible.start + fraction * span, data[0].t, data.at(-1).t - span);
  return start !== visible.start ? { start, end: start + span } : null;
}

export function summarizePeriod(data, { start, end }, getValue) {
  let first, last, high, low;
  for (const row of data) {
    if (!(row.t >= start && row.t <= end)) continue;
    const point = { t: row.t, value: getValue(row) };
    if (!first) first = point;
    last = point;
    if (!high || point.value > high.value) high = point;
    if (!low || point.value < low.value) low = point;
  }
  if (!first || first === last) return null;
  const change = last.value - first.value;
  return { first, last, high, low, change, percentChange: change / first.value * 100,
    days: Math.round((last.t - first.t) / DAY) + 1 };
}

// everything a renderer needs for one window: preset button states, the first pressed preset, and the period summary
export function describeWindow(data, range, getValue, presetMonths = PRESET_MONTHS) {
  const spanDays = (data.at(-1).t - data[0].t) / DAY;
  const visibleDays = (range.end - range.start) / DAY;
  const presets = presetMonths.map((months) => {
    const presetDays = months * DAYS_PER_MONTH;
    const disabled = presetDays - PRESET_SLACK_DAYS > spanDays;
    return {
      months,
      disabled,
      hidden: months >= 36 && disabled, // the long presets only appear once there is enough history
      pressed: !disabled && Math.abs(visibleDays - Math.min(presetDays, spanDays)) < PRESET_TOLERANCE_DAYS,
    };
  });
  return {
    presets,
    pressedMonths: presets.find((preset) => preset.pressed)?.months ?? null,
    summary: summarizePeriod(data, range, getValue),
  };
}

const browserFrames = {
  request: (callback) => requestAnimationFrame(callback),
  cancel: (handle) => cancelAnimationFrame(handle),
  now: () => performance.now(),
  reducedMotion: () => matchMedia("(prefers-reduced-motion: reduce)").matches,
};

// Remembers one window per history key (gold, USD, JPY, …), so each keeps its own range when you switch back to it.
// `draw(range, false)` is an animation frame; `draw(range, true)` is the settled window.
export function createDateWindow(draw, frames = browserFrames) {
  const selections = new Map();
  let key;
  let data = [];
  let handle;

  function cancel() {
    if (handle !== undefined) frames.cancel(handle);
    handle = undefined;
  }

  const current = () => selections.get(key) ?? recentWindow(data, DEFAULT_MONTHS);

  function select(range, from) {
    cancel();
    selections.set(key, range);
    if (!from || sameWindow(from, range) || frames.reducedMotion()) {
      draw(range, true);
      return;
    }
    const startedAt = frames.now();
    function frame(now) {
      const progress = clamp((now - startedAt) / TRANSITION_MS, 0, 1);
      if (progress === 1) {
        handle = undefined;
        draw(range, true);
        return;
      }
      const ease = progress < 0.5 ? 4 * progress ** 3 : 1 - (-2 * progress + 2) ** 3 / 2;
      draw({ start: from.start + (range.start - from.start) * ease, end: from.end + (range.end - from.end) * ease }, false);
      handle = frames.request(frame);
    }
    handle = frames.request(frame);
  }

  const moved = (range) => { if (range) select(range); };

  return {
    // switching history or data stops a transition that was heading for the old one
    use(nextKey, nextData) {
      cancel();
      key = nextKey;
      data = nextData;
    },
    current,
    cancel,
    preset: (months, from) => select(recentWindow(data, months), from),
    zoom: (visible, factor, pivot) => moved(zoomWindow(data, visible, factor, pivot)),
    pan: (visible, fraction) => moved(panWindow(data, visible, fraction)),
    accept: (visible) => select(visible), // the user dragged the chart or the timeline
  };
}
