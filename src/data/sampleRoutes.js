export const TRANSPORT_MODES = [
  {
    id: 'walking',
    label: 'Walking',
    shortLabel: 'Walk',
    speedKmh: 4.5,
    description: 'Sidewalk continuity, active shops, and bright streetlamps',
  },
  {
    id: 'cab',
    label: 'Cab / Taxi',
    shortLabel: 'Cab',
    speedKmh: 24,
    description: 'Main arterial corridors, CCTV intersections, and traffic flow',
  },
  {
    id: 'scooter',
    label: 'Bike / Scooter',
    shortLabel: 'Scooter',
    speedKmh: 26,
    description: 'Well-lit divided avenues avoiding isolated service lanes',
  },
  {
    id: 'cycling',
    label: 'Cycling',
    shortLabel: 'Cycle',
    speedKmh: 15,
    description: 'Low-speed calm avenues with high evening visibility',
  },
  {
    id: 'transit',
    label: 'Public Transport',
    shortLabel: 'Transit',
    speedKmh: 22,
    description: 'Namma Metro & BMTC hubs with staffed station access',
  },
];

export const BENGALURU_LOCATIONS = [
  {
    id: 'indiranagar-metro',
    name: 'Indiranagar Metro Station',
    area: '100 Feet Road, Indiranagar',
    coords: [12.9784, 77.6408],
  },
  {
    id: 'koramangala-4',
    name: 'Koramangala 4th Block',
    area: 'Sony World Junction',
    coords: [12.9352, 77.6245],
  },
  {
    id: 'mg-road',
    name: 'MG Road Metro Station',
    area: 'Mahatma Gandhi Road',
    coords: [12.9756, 77.6066],
  },
  {
    id: 'hsr-sector-2',
    name: 'HSR Layout Sector 2',
    area: '27th Main Road',
    coords: [12.9121, 77.6446],
  },
  {
    id: 'jayanagar-4',
    name: 'Jayanagar 4th Block Complex',
    area: '11th Main Road',
    coords: [12.9279, 77.5838],
  },
  {
    id: 'whitefield-itpl',
    name: 'ITPL Main Gate, Whitefield',
    area: 'Whitefield Main Road',
    coords: [12.9855, 77.7363],
  },
  {
    id: 'majestic',
    name: 'Kempegowda Bus Station (Majestic)',
    area: 'Gandhi Nagar',
    coords: [12.9767, 77.5713],
  },
  {
    id: 'hebbal',
    name: 'Hebbal Transit Hub',
    area: 'Outer Ring Road Junction',
    coords: [13.0358, 77.5970],
  },
];

export const BENGALURU_FACILITIES = [
  {
    id: 'fac-ps-1',
    name: 'Indiranagar Police Station',
    type: 'police',
    typeLabel: 'Police Station',
    coords: [12.9762, 77.6382],
    hours: 'Open 24 Hours',
    contact: 'Demo Helpline 112',
  },
  {
    id: 'fac-ps-2',
    name: 'Koramangala Police Station',
    type: 'police',
    typeLabel: 'Police Station',
    coords: [12.9378, 77.6218],
    hours: 'Open 24 Hours',
    contact: 'Demo Helpline 112',
  },
  {
    id: 'fac-ps-3',
    name: 'Cubbon Park Police Station',
    type: 'police',
    typeLabel: 'Police Station',
    coords: [12.9776, 77.5964],
    hours: 'Open 24 Hours',
    contact: 'Demo Helpline 112',
  },
  {
    id: 'fac-ps-4',
    name: 'HSR Layout Police Station',
    type: 'police',
    typeLabel: 'Police Station',
    coords: [12.9144, 77.6377],
    hours: 'Open 24 Hours',
    contact: 'Demo Helpline 112',
  },
  {
    id: 'fac-hosp-1',
    name: 'Manipal Hospital Hal Old Airport Rd',
    type: 'hospital',
    typeLabel: 'Hospital (24/7 ER)',
    coords: [12.9589, 77.6489],
    hours: '24/7 Emergency',
    contact: 'Emergency Care Desk',
  },
  {
    id: 'fac-hosp-2',
    name: 'St. Johns Medical College Hospital',
    type: 'hospital',
    typeLabel: 'Hospital (24/7 ER)',
    coords: [12.9293, 77.6209],
    hours: '24/7 Emergency',
    contact: 'Emergency Care Desk',
  },
  {
    id: 'fac-hosp-3',
    name: 'St. Martha’s Hospital',
    type: 'hospital',
    typeLabel: 'Hospital (24/7 ER)',
    coords: [12.9721, 77.5861],
    hours: '24/7 Emergency',
    contact: 'Emergency Care Desk',
  },
  {
    id: 'fac-transit-1',
    name: 'Halasuru Namma Metro Station',
    type: 'transit',
    typeLabel: 'Metro & Transit Hub',
    coords: [12.9765, 77.6267],
    hours: '05:00 – 23:00',
    contact: 'Staffed Station Concourse',
  },
  {
    id: 'fac-transit-2',
    name: 'Domlur TTMC Bus Hub',
    type: 'transit',
    typeLabel: 'BMTC Transit Hub',
    coords: [12.9612, 77.6387],
    hours: '05:30 – 23:30',
    contact: 'Transit Helpdesk',
  },
  {
    id: 'fac-transit-3',
    name: 'Trinity Namma Metro Station',
    type: 'transit',
    typeLabel: 'Metro & Transit Hub',
    coords: [12.9730, 77.6170],
    hours: '05:00 – 23:00',
    contact: 'Staffed Station Concourse',
  },
  {
    id: 'fac-kiosk-1',
    name: '100 Ft Rd Pink Suraksha Booth (Demo)',
    type: 'kiosk',
    typeLabel: '24/7 Safe Kiosk',
    coords: [12.9685, 77.6409],
    hours: 'Open 24 Hours',
    contact: 'Lit Public Help Point',
  },
  {
    id: 'fac-kiosk-2',
    name: 'Sony World Junction Safety Booth (Demo)',
    type: 'kiosk',
    typeLabel: '24/7 Safe Kiosk',
    coords: [12.9369, 77.6279],
    hours: 'Open 24 Hours',
    contact: 'Lit Public Help Point',
  },
  {
    id: 'fac-kiosk-3',
    name: 'Brigade Rd Junction Help Point (Demo)',
    type: 'kiosk',
    typeLabel: '24/7 Safe Kiosk',
    coords: [12.9742, 77.6075],
    hours: 'Open 24 Hours',
    contact: 'Lit Public Help Point',
  },
];

export const QUICK_CORRIDORS = [
  {
    id: 'corridor-1',
    label: 'Indiranagar Metro → Koramangala 4th Block',
    source: 'Indiranagar Metro Station',
    destination: 'Koramangala 4th Block',
  },
  {
    id: 'corridor-2',
    label: 'MG Road Metro → HSR Layout Sector 2',
    source: 'MG Road Metro Station',
    destination: 'HSR Layout Sector 2',
  },
  {
    id: 'corridor-3',
    label: 'Majestic Hub → Jayanagar 4th Block',
    source: 'Kempegowda Bus Station (Majestic)',
    destination: 'Jayanagar 4th Block Complex',
  },
];

export const SAMPLE_STATISTICS = [
  {
    id: 'stat-1',
    value: '92%',
    label: 'Streetlight Corridor Coverage (Sample)',
    context: 'Average lit segment ratio along safety-prioritized Bengaluru demo routes.',
  },
  {
    id: 'stat-2',
    value: '+6 min',
    label: 'Typical Safety Trade-Off (Sample)',
    context: 'Median extra travel time compared to unlit inner-road shortcuts in demo trials.',
  },
  {
    id: 'stat-3',
    value: '350 m',
    label: 'Nearest Safe Hub Spacing (Sample)',
    context: 'Average spacing between transit stations, hospitals, and 24/7 kiosks on primary corridors.',
  },
  {
    id: 'stat-4',
    value: '5 Modes',
    label: 'Multimodal Safety Scoring',
    context: 'Tailored risk weighting across walking, cab, scooter, cycling, and public transit.',
  },
];

export const DEMO_TESTIMONIALS = [
  {
    id: 'test-1',
    name: 'Ananya Rao',
    role: 'Senior Software Engineer · Bengaluru (Fictional Demo Profile)',
    avatar: '/src/assets/images/testimonial_ananya_1795626878876.jpg',
    quote:
      'Leaving the office after 8:30 PM used to mean guessing which side streets were well lit. Seeing a +5 minute route along 100 Feet Road with active storefronts and metro access makes choosing the calmer path effortless.',
  },
  {
    id: 'test-2',
    name: 'Meera Subramanian',
    role: 'Urban Architect · Bengaluru (Fictional Demo Profile)',
    avatar: '/src/assets/images/testimonial_meera_1795626878629.jpg',
    quote:
      'What stands out is transparency: SurakshaRoute never promises a guarantee—it explains why a corridor scores higher based on lighting, transit density, and open commercial junctions so I can decide.',
  },
];

/** Suggestions for the offline demo: only the built-in sample places, never an invented spot. */
export function findSamplePlaces(query) {
  const q = typeof query === 'string' ? query.trim().toLowerCase() : '';
  if (q.length < 2) return [];
  return BENGALURU_LOCATIONS.filter(
    (loc) => loc.name.toLowerCase().includes(q) || loc.area.toLowerCase().includes(q)
  )
    .slice(0, 5)
    .map((loc) => ({ label: `${loc.name}, ${loc.area}`, lat: loc.coords[0], lon: loc.coords[1] }));
}

/**
 * Find a start or end point for the offline demo.
 * A picked suggestion (exact coordinates) is used as is. Typed text must match a sample place;
 * the demo never invents a point for a name it does not know, because that pin would be random.
 */
function findLocationCoords(query, fallbackIndex = 0, pickedCoords = null) {
  if (Array.isArray(pickedCoords) && pickedCoords.length === 2) {
    const known = BENGALURU_LOCATIONS.find(
      (loc) => loc.coords[0] === pickedCoords[0] && loc.coords[1] === pickedCoords[1]
    );
    return known || { id: 'picked', name: String(query || 'Selected place'), area: '', coords: pickedCoords };
  }
  if (!query || typeof query !== 'string' || !query.trim()) {
    return BENGALURU_LOCATIONS[fallbackIndex];
  }
  const normalized = query.trim().toLowerCase();
  const match =
    normalized.length >= 3 &&
    (BENGALURU_LOCATIONS.find((loc) => loc.name.toLowerCase() === normalized) ||
      BENGALURU_LOCATIONS.find((loc) => normalized.includes(loc.name.toLowerCase())) ||
      BENGALURU_LOCATIONS.find((loc) => loc.name.toLowerCase().includes(normalized)));
  if (match) return match;
  const examples = BENGALURU_LOCATIONS.slice(0, 3).map((loc) => loc.name).join(', ');
  throw new Error(
    `The offline demo only knows a few sample places in Bengaluru (for example ${examples}), ` +
      `so it cannot place "${query.trim()}" on the map. Pick a suggestion from the list. ` +
      'To search real places, connect the backend (set VITE_API_BASE_URL).'
  );
}

function haversineKm(a, b) {
  const toRad = (deg) => (deg * Math.PI) / 180;
  const R = 6371;
  const dLat = toRad(b[0] - a[0]);
  const dLng = toRad(b[1] - a[1]);
  const lat1 = toRad(a[0]);
  const lat2 = toRad(b[0]);
  const sinDLat = Math.sin(dLat / 2);
  const sinDLng = Math.sin(dLng / 2);
  const h = sinDLat * sinDLat + Math.cos(lat1) * Math.cos(lat2) * sinDLng * sinDLng;
  return 2 * R * Math.asin(Math.sqrt(h));
}

function interpolatePath(start, end, midOffsets) {
  const points = [start];
  const steps = midOffsets.length;
  for (let i = 0; i < steps; i += 1) {
    const t = (i + 1) / (steps + 1);
    const lat = start[0] + (end[0] - start[0]) * t + midOffsets[i][0];
    const lng = start[1] + (end[1] - start[1]) * t + midOffsets[i][1];
    points.push([Number(lat.toFixed(5)), Number(lng.toFixed(5))]);
  }
  points.push(end);
  return points;
}

function calculatePolylineKm(points) {
  let total = 0;
  for (let i = 1; i < points.length; i += 1) {
    total += haversineKm(points[i - 1], points[i]);
  }
  return Math.max(1.2, Number((total * 1.18).toFixed(1)));
}

function getRelevantFacilities(waypoints) {
  const scored = BENGALURU_FACILITIES.map((fac) => {
    let minDist = Infinity;
    waypoints.forEach((wp) => {
      const d = haversineKm(wp, fac.coords);
      if (d < minDist) minDist = d;
    });
    return {
      ...fac,
      distanceKm: Number(minDist.toFixed(2)),
      distanceText: minDist < 1 ? `${Math.round(minDist * 1000)} m from corridor` : `${minDist.toFixed(1)} km from corridor`,
    };
  });
  return scored.sort((a, b) => a.distanceKm - b.distanceKm).slice(0, 8);
}

export function buildSampleRouteSearch({
  source,
  destination,
  mode = 'walking',
  travelDateTime = '',
  maxExtraMinutes = 15,
  sourceCoords = null,
  destinationCoords = null,
}) {
  const srcLoc = findLocationCoords(source, 0, sourceCoords);
  const dstLoc = findLocationCoords(destination, 1, destinationCoords);

  // Ensure source and destination aren't identical coordinates
  const safeDstCoords =
    srcLoc.coords[0] === dstLoc.coords[0] && srcLoc.coords[1] === dstLoc.coords[1]
      ? [dstLoc.coords[0] - 0.028, dstLoc.coords[1] - 0.016]
      : dstLoc.coords;

  const modeMeta = TRANSPORT_MODES.find((m) => m.id === mode) || TRANSPORT_MODES[0];
  const speed = modeMeta.speedKmh;

  const isEvening = (() => {
    if (!travelDateTime) return true;
    const hour = new Date(travelDateTime).getHours();
    return Number.isNaN(hour) ? true : hour >= 18 || hour < 6;
  })();

  const fastestWaypoints = interpolatePath(srcLoc.coords, safeDstCoords, [
    [-0.0035, -0.0042],
    [-0.0022, -0.0025],
    [0.0012, -0.0018],
  ]);

  const safestWaypoints = interpolatePath(srcLoc.coords, safeDstCoords, [
    [0.0045, 0.0058],
    [0.0062, 0.0042],
    [0.0036, 0.0029],
  ]);

  const balancedWaypoints = interpolatePath(srcLoc.coords, safeDstCoords, [
    [0.0018, 0.0024],
    [0.0025, 0.0015],
    [0.0011, 0.0012],
  ]);

  const fastestDist = calculatePolylineKm(fastestWaypoints);
  const safestDist = Number((fastestDist * 1.19 + 0.4).toFixed(1));
  const balancedDist = Number((fastestDist * 1.09 + 0.2).toFixed(1));

  const fastestDuration = Math.max(8, Math.round((fastestDist / speed) * 60));
  const rawSafeExtra = Math.max(4, Math.min(maxExtraMinutes, Math.round(fastestDuration * 0.24)));
  const safestDuration = fastestDuration + rawSafeExtra;
  const balancedExtra = Math.max(2, Math.round(rawSafeExtra * 0.55));
  const balancedDuration = fastestDuration + balancedExtra;

  const safeScore = isEvening ? 88 : 92;
  const balancedScore = isEvening ? 74 : 79;
  const fastestScore = isEvening ? 54 : 64;

  const routes = [
    {
      id: `route-safest-${mode}`,
      name: 'Safety-Prioritized Arterial Corridor',
      type: 'safest',
      mode,
      modeLabel: modeMeta.label,
      estimatedSafetyScore: safeScore,
      riskLevel: 'Low',
      distanceKm: safestDist,
      durationMin: safestDuration,
      additionalMinutes: rawSafeExtra,
      lightingCoveragePct: 94,
      cctvDensityLabel: 'High (Traffic & Commercial)',
      footfallLevel: isEvening ? 'Active evening storefronts' : 'High daytime footfall',
      policeProximityKm: 0.4,
      isRecommended: true,
      recommendationReason: `Adds ${rawSafeExtra} min compared to the shortest shortcut, but keeps 94% of your ${modeMeta.label.toLowerCase()} journey along divided, brightly lit arterial roads with 24/7 transit junctions and nearby emergency facilities.`,
      advantages: [
        '94% estimated streetlamp coverage with continuous commercial frontage',
        'Passes within 400 m of staffed police station and Namma Metro concourse',
        'Avoids unlit residential cut-throughs and narrow dead-end lanes',
        `Tailored for ${modeMeta.label.toLowerCase()} visibility and reliable emergency pull-off points`,
      ],
      cautionNotes: [
        `Adds +${rawSafeExtra} min travel time (${safestDist} km total) vs fastest route`,
        'Moderate signal wait times at major junction intersections',
      ],
      waypoints: safestWaypoints,
      segments: [
        { name: `${srcLoc.name} Main Avenue`, lighting: 'Bright LED', risk: 'Low', lengthKm: Number((safestDist * 0.35).toFixed(1)) },
        { name: '100 Feet / Inner Ring Arterial', lighting: 'Continuous Streetlamps', risk: 'Low', lengthKm: Number((safestDist * 0.4).toFixed(1)) },
        { name: `${dstLoc.name} Approach Rd`, lighting: 'Lit Commercial Corridor', risk: 'Low', lengthKm: Number((safestDist * 0.25).toFixed(1)) },
      ],
      safetyFacilities: getRelevantFacilities(safestWaypoints),
    },
    {
      id: `route-balanced-${mode}`,
      name: 'Balanced Transit Connector',
      type: 'balanced',
      mode,
      modeLabel: modeMeta.label,
      estimatedSafetyScore: balancedScore,
      riskLevel: 'Moderate',
      distanceKm: balancedDist,
      durationMin: balancedDuration,
      additionalMinutes: balancedExtra,
      lightingCoveragePct: 78,
      cctvDensityLabel: 'Moderate (Main Junctions)',
      footfallLevel: 'Moderate mixed-use streets',
      policeProximityKm: 0.9,
      isRecommended: false,
      recommendationReason:
        'Balances travel time and main-road visibility, though two intermediate connector blocks have lower late-evening footfall.',
      advantages: [
        `Only +${balancedExtra} min slower than the fastest shortcut`,
        'Follows secondary bus corridors for ~75% of the distance',
      ],
      cautionNotes: [
        'Two intermediate residential blocks have sparse late-evening footfall',
        'Lower streetlamp spacing near park perimeter segment',
      ],
      waypoints: balancedWaypoints,
      segments: [
        { name: `${srcLoc.name} Connector`, lighting: 'Standard Streetlamps', risk: 'Low', lengthKm: Number((balancedDist * 0.4).toFixed(1)) },
        { name: 'Cross-Sector Link Road', lighting: 'Partial Shade / Dim', risk: 'Moderate', lengthKm: Number((balancedDist * 0.35).toFixed(1)) },
        { name: `${dstLoc.name} Main Gate`, lighting: 'Bright LED', risk: 'Low', lengthKm: Number((balancedDist * 0.25).toFixed(1)) },
      ],
      safetyFacilities: getRelevantFacilities(balancedWaypoints),
    },
    {
      id: `route-fastest-${mode}`,
      name: 'Fastest Direct Shortcut',
      type: 'fastest',
      mode,
      modeLabel: modeMeta.label,
      estimatedSafetyScore: fastestScore,
      riskLevel: 'Elevated',
      distanceKm: fastestDist,
      durationMin: fastestDuration,
      additionalMinutes: 0,
      lightingCoveragePct: 52,
      cctvDensityLabel: 'Low (Minimal Junction Coverage)',
      footfallLevel: isEvening ? 'Quiet / Low evening activity' : 'Moderate',
      policeProximityKm: 1.6,
      isRecommended: false,
      recommendationReason:
        'Shortest distance, but cuts through poorly lit interior lanes with limited evening visibility and fewer open establishments.',
      advantages: [
        `Shortest path (${fastestDist} km · ${fastestDuration} min estimated)`,
        'Fewer traffic signal stops during peak hours',
      ],
      cautionNotes: [
        'Passes through dimly lit interior lane segments after dusk',
        'Limited commercial activity and 1.6 km away from nearest police post',
        'Fewer public transit fallback options along mid-route',
      ],
      waypoints: fastestWaypoints,
      segments: [
        { name: `${srcLoc.name} Back Lane`, lighting: 'Dim / Intermittent', risk: 'Elevated', lengthKm: Number((fastestDist * 0.45).toFixed(1)) },
        { name: 'Interior Shortcut Street', lighting: 'Tree-obscured lamps', risk: 'Elevated', lengthKm: Number((fastestDist * 0.3).toFixed(1)) },
        { name: `${dstLoc.name} Side Access`, lighting: 'Standard Streetlamps', risk: 'Moderate', lengthKm: Number((fastestDist * 0.25).toFixed(1)) },
      ],
      safetyFacilities: getRelevantFacilities(fastestWaypoints),
    },
  ];

  return {
    searchId: `search-${Date.now()}`,
    isDemoData: true,
    disclaimer:
      'Estimated Safety Scores and corridor conditions shown in this preview are sample Bengaluru demo data, not verified real-time safety guarantees.',
    source: {
      label: srcLoc.name,
      area: srcLoc.area,
      coords: srcLoc.coords,
    },
    destination: {
      label: dstLoc.name,
      area: dstLoc.area,
      coords: safeDstCoords,
    },
    mode,
    modeLabel: modeMeta.label,
    travelDateTime: travelDateTime || new Date().toISOString().slice(0, 16),
    maxExtraMinutes,
    routes,
  };
}