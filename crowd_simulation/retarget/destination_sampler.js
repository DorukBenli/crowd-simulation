// Browser implementation of the campus checkpoint's velocity-parameterized DDIM sampler.
function normalNoise(seed) {
  let state = seed >>> 0;
  function uniform() {
    state = (Math.imul(1664525, state) + 1013904223) >>> 0;
    return (state + 0.5) / 4294967296;
  }
  return () => Math.sqrt(-2 * Math.log(uniform())) * Math.cos(2 * Math.PI * uniform());
}

function dense(input, layer, activate) {
  return layer.w.map((row, i) => {
    let sum = layer.b[i];
    for (let j = 0; j < row.length; j++) sum += input[j] * row[j];
    return activate ? sum / (1 + Math.exp(-sum)) : sum;
  });
}

function closestOption(clean, options, scale) {
  let winner = 0, min = Infinity;
  options.forEach((option, i) => {
    let sum = 0;
    for (let j = 0; j < clean.length; j += 2) {
      sum += Math.hypot((clean[j] - option[j]) * scale[0], (clean[j+1] - option[j+1]) * scale[1]);
    }
    if (sum < min) { min = sum; winner = i; }
  });
  return winner;
}

function sampleRoute(model, trip, initialNoise) {
  let noisy = initialNoise;
  for (const step of model.steps) {
    let velocity = [...noisy, ...step.time, trip.distanceFeature, ...trip.shape];
    model.layers.forEach((layer, i) => { velocity = dense(velocity, layer, i < model.layers.length - 1); });
    const a = Math.sqrt(step.alpha), b = Math.sqrt(1 - step.alpha);
    const clean = noisy.map((v, j) => Math.max(-4, Math.min(4, a*v - b*velocity[j])));
    if (step.guided) {
      const target = trip.options[closestOption(clean, trip.options, model.scale)];
      for (let j = 0; j < clean.length; j++) clean[j] = (clean[j] + target[j]) / 2;
    }
    noisy = clean.map((v, j) => Math.sqrt(step.next)*v + Math.sqrt(1-step.next)*(noisy[j]-a*v)/b);
  }
  const guide = trip.guide, start = guide[0], end = guide[guide.length - 1];
  const dx = end[0] - start[0], dy = end[1] - start[1];
  const inside = guide.slice(1, -1).map(([x, y], i) => {
    const along = noisy[2*i] * model.scale[0] + model.mean[2*i];
    const across = noisy[2*i+1] * model.scale[1] + model.mean[2*i+1];
    return [x + along*dx - across*dy, y + along*dy + across*dx];
  });
  return {raw: [start, ...inside, end], routeIndex: closestOption(noisy, trip.options, model.scale)};
}

function distanceToTrace(point, path) {
  let best = Infinity;
  for (let i = 1; i < path.length; i++) {
    const [x, y] = path[i-1], dx = path[i][0]-x, dy = path[i][1]-y;
    const length2 = dx*dx + dy*dy;
    const t = length2 ? Math.max(0, Math.min(1, ((point[0]-x)*dx + (point[1]-y)*dy)/length2)) : 0;
    best = Math.min(best, Math.hypot(point[0]-x-t*dx, point[1]-y-t*dy));
  }
  return best;
}

function rankDestinations(data, origin, observation, seed) {
  const normal = normalNoise(seed);
  return origin.trips.map((trip, destination) => {
    const samples = Array.from({length: 5}, () => {
      const result = sampleRoute(data.model, trip, data.model.mean.map(normal));
      return {...result, distance: distanceToTrace(observation, result.raw)};
    });
    samples.sort((a, b) => a.distance - b.distance);
    return {destination, ...samples[2]};
  }).sort((a, b) => a.distance - b.distance || a.destination - b.destination);
}
