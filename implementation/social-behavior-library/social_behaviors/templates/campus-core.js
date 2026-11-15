/* Pure schedule compiler shared by the browser and Node parity verification. */
(function (root) {
  'use strict';
  const roleNames = {student: 'Student', professor: 'Professor', staff: 'Staff', visitor: 'Visitor'};
  function activity(place, role) {
    if (!roleNames[role]) throw Error('Unknown role');
    let verb = 'Stay', kind = place.place_type;
    if (['classroom', 'lecture_theatre'].includes(kind)) verb = {student: 'Attend class', professor: 'Teach class', staff: 'Visit classroom', visitor: 'Visit classroom'}[role];
    else if (kind === 'cafe') verb = 'Take a cafe break';
    else if (kind === 'library') verb = role === 'student' ? 'Study in library' : 'Work in library';
    else if (['corridor', 'stairs', 'gate', 'outdoor', 'courtyard', 'parking'].includes(kind)) verb = 'Pause';
    else if (kind === 'residence') verb = 'Visit residence';
    return verb + ' at ' + place.label;
  }
  function rng(seed) {
    let value = seed >>> 0;
    return () => {value += 0x6D2B79F5; let t = value; t = Math.imul(t ^ t >>> 15, t | 1); t ^= t + Math.imul(t ^ t >>> 7, t | 61); return ((t ^ t >>> 14) >>> 0) / 4294967296;};
  }
  function compile(asset, places, options = {}) {
    const {role = 'student', sampleIndex = 0, timeScale = 1, start = 0, travelMinutes = 2, id = 'agent-1'} = options;
    if (!Number.isFinite(timeScale) || timeScale <= 0 || !Number.isFinite(start) || start < 0 || !Number.isFinite(travelMinutes) || travelMinutes < 0 || !Number.isInteger(sampleIndex)) throw Error('Invalid controls');
    const sample = asset.movement.timing.samples[sampleIndex];
    if (!sample) throw Error('Invalid sample index');
    const merged = [];
    asset.place_route.forEach((key, i) => {
      if (merged.length && merged.at(-1).place_id === key) {
        const last = merged.at(-1); last.observed_minutes += sample.durations_minutes[i]; last.source_steps.push(i); last.censored ||= sample.censored[i];
      } else merged.push({place_id: key, observed_minutes: sample.durations_minutes[i], source_steps: [i], censored: sample.censored[i]});
    });
    const events = []; let cursor = start;
    merged.forEach((stay, i) => {
      const key = stay.place_id, place = asset.places[key], point = places[key].position, duration = stay.observed_minutes * timeScale;
      events.push({...stay, type: 'stay', start: cursor, end: cursor + duration, from: point.slice(), to: point.slice(), activity: activity(place, role), activity_status: 'assigned_scenario_activity', place_label: place.label}); cursor += duration;
      if (i + 1 < merged.length) {
        const target = merged[i + 1].place_id, duration = travelMinutes * timeScale;
        events.push({type: 'move', start: cursor, end: cursor + duration, from: point.slice(), to: places[target].position.slice(), from_place: key, to_place: target, activity: 'Go to ' + asset.places[target].label, timing_source: 'authored'}); cursor += duration;
      }
    });
    if (!Number.isFinite(cursor)) throw Error('Schedule overflow');
    return {id, role, role_status: 'assigned_scenario_role', asset_id: asset.id, asset_sha256: asset.sha256, sample_index: sampleIndex, time_scale: timeScale, start, end: cursor, events, observed_minutes_before_scale: sample.durations_minutes.reduce((a,b)=>a+b,0), suppressed_same_place_changes: asset.place_route.length - merged.length, geometry_source: 'schematic_or_user_supplied', travel_minutes: travelMinutes};
  }
  function position(agent, minute) {
    const event = agent.events.find(e => minute < e.end) || agent.events.at(-1);
    const fraction = event.end === event.start ? 1 : Math.min(1, Math.max(0, (minute-event.start)/(event.end-event.start)));
    return {position: event.from.map((v,i)=>v + fraction * (event.to[i]-v)), activity: minute < agent.start ? 'Not started' : minute >= agent.end ? 'Finished' : event.activity, phase: minute < agent.start ? 'pending' : minute >= agent.end ? 'finished' : event.type, event};
  }
  const core = {compile, position, rng, activity, roleNames};
  if (typeof module !== 'undefined' && module.exports) module.exports = core;
  else root.CampusCore = core;
})(typeof globalThis !== 'undefined' ? globalThis : this);
