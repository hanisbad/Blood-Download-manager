// SVG viewBox 0 0 100 100. The caller owns the clip, clock and paint.
function liquidPaths(fill, phase, energy) {
  const level = 100 * (1 - Math.max(0, Math.min(1, fill)));
  const motion = Math.max(0, Math.min(1, energy));
  const scale = Math.min(1, level / 17, (100 - level) / 17);
  const sway = motion * Math.sin(phase);
  const heave = motion * Math.cos(phase);
  const point = (offset) => Math.round((level + scale * offset) * 100) / 100;

  // Equal spans and balanced control heights keep the mean at the fill line.
  // Matching tangents at x=50 let one broad crest roll across the middle.
  function wave(mid, slope, tilt) {
    const edge = 1.6;
    const shoulder = edge - 2 * mid;
    return [
      -edge - tilt, shoulder - slope, mid - slope, mid,
      mid + slope, shoulder + slope, -edge + tilt
    ];
  }

  function body([a, b, c, d, e, f, g]) {
    // Extend below the clip so a tilt cannot open a gap under the liquid.
    return `M0 ${point(a)} C16.67 ${point(b)} 33.33 ${point(c)} 50 ${point(d)}` +
      ` C66.67 ${point(e)} 83.33 ${point(f)} 100 ${point(g)} L100 110 H0 Z`;
  }

  const front = wave(0.5 + 2.2 * heave, 5.9 + 6.1 * sway, -1.6 + 2.5 * sway);
  const back = wave(-0.7 - 1.8 * sway, -4.6 - 4.1 * heave, 1.8 - 2 * heave);

  // Subdivide the first cubic at its midpoint to trace just x=25..50.
  const [a, b, c, d] = front;
  const glint = (offset) => point(offset + 1.5);
  const shine = scale === 0 ? '' :
    `M25 ${glint((a + 3*b + 3*c + d) / 8)} C33.33 ${glint((b + 2*c + d) / 4)}` +
    ` 41.67 ${glint((c + d) / 2)} 50 ${glint(d)}`;
  return { front: body(front), back: body(back), shine };
}
