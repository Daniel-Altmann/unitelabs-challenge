const IDLE_CAP = 18;

export function makeScale(events, duration, compress) {
  const working = events.filter(event => event.kind !== 'wait');
  const idle = compress ? events.filter(event =>
    event.kind === 'wait' && event.t_end - event.t_start >= 60
    && !working.some(other => other.t_start < event.t_end && other.t_end > event.t_start)
  ).sort((a, b) => a.t_start - b.t_start) : [];
  const breaks = [];
  let previousEnd = 0;
  let removed = 0;
  for (const item of idle) {
    if (item.t_start < previousEnd) continue;
    const start = item.t_start - removed;
    const saving = item.t_end - item.t_start - IDLE_CAP;
    breaks.push({ start, end: start + IDLE_CAP, realStart: item.t_start, realEnd: item.t_end, removed, saving });
    removed += saving;
    previousEnd = item.t_end;
  }
  const visibleDuration = Math.max(0.01, duration - removed);

  function forward(real) {
    for (const item of breaks) {
      if (real < item.realStart) return real - item.removed;
      if (real < item.realEnd) {
        return item.start + IDLE_CAP * (real - item.realStart) / (item.realEnd - item.realStart);
      }
    }
    return real - removed;
  }

  function inverse(display) {
    for (const item of breaks) {
      if (display < item.start) return display + item.removed;
      if (display < item.end) {
        return item.realStart + (item.realEnd - item.realStart) * (display - item.start) / IDLE_CAP;
      }
    }
    return display + removed;
  }

  return { breaks, visibleDuration, forward, inverse, percent: real => forward(real) / visibleDuration * 100 };
}
