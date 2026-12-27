import React, { useEffect, useMemo, useState } from 'react';
import L from 'leaflet';
import { MapContainer, TileLayer, Polyline, Marker, Popup, useMap } from 'react-leaflet';
import { Plus, Minus, LocateFixed, Shield, Hospital, TrainFront, Store } from 'lucide-react';

function createDivIcon(html, size = [28, 28], anchor = [14, 14]) {
  return L.divIcon({
    className: 'sr-map-pin',
    html,
    iconSize: size,
    iconAnchor: anchor,
    popupAnchor: [0, -anchor[1] + 2],
  });
}

const SOURCE_ICON = createDivIcon(
  `<div style="width:28px;height:28px;border-radius:9999px;background:#0b172a;border:3px solid #ffffff;box-shadow:0 3px 10px rgba(11,23,42,0.35);display:flex;align-items:center;justify-content:center;color:#fff;font-weight:700;font-size:11px;font-family:Plus Jakarta Sans,sans-serif;">A</div>`
);

const DEST_ICON = createDivIcon(
  `<div style="width:28px;height:28px;border-radius:9999px;background:#059669;border:3px solid #ffffff;box-shadow:0 3px 10px rgba(5,150,105,0.4);display:flex;align-items:center;justify-content:center;color:#fff;font-weight:700;font-size:11px;font-family:Plus Jakarta Sans,sans-serif;">B</div>`
);

const LIVE_GPS_ICON = createDivIcon(
  `<div style="width:32px;height:32px;border-radius:9999px;background:rgba(11,23,42,0.18);display:flex;align-items:center;justify-content:center;">
    <div style="width:16px;height:16px;border-radius:9999px;background:#059669;border:3px solid #ffffff;box-shadow:0 2px 8px rgba(0,0,0,0.35);"></div>
  </div>`,
  [32, 32],
  [16, 16]
);

const DEVIATION_GPS_ICON = createDivIcon(
  `<div style="width:32px;height:32px;border-radius:9999px;background:rgba(217,119,6,0.25);display:flex;align-items:center;justify-content:center;">
    <div style="width:16px;height:16px;border-radius:9999px;background:#d97706;border:3px solid #ffffff;box-shadow:0 2px 8px rgba(0,0,0,0.35);"></div>
  </div>`,
  [32, 32],
  [16, 16]
);

function getFacilityIcon(type, open24 = false) {
  const palette = {
    police: { bg: '#0b172a', label: 'P' },
    hospital: { bg: '#0e7490', label: '+' },
    transit: { bg: '#2563eb', label: 'M' },
    kiosk: { bg: '#059669', label: 'S' },
  };
  const cfg = palette[type] || palette.kiosk;
  return createDivIcon(
    `<div style="width:22px;height:22px;border-radius:6px;background:${cfg.bg};border:2px solid #ffffff;box-shadow:0 2px 6px rgba(15,23,42,0.3);display:flex;align-items:center;justify-content:center;color:#fff;font-weight:700;font-size:11px;font-family:Plus Jakarta Sans,sans-serif;position:relative;${open24 ? 'outline:2px solid #f59e0b;' : ''}">${cfg.label}${open24 ? '<span style="position:absolute;top:-9px;right:-12px;background:#f59e0b;color:#111827;border-radius:6px;padding:0 3px;font-size:8px;line-height:12px;">24/7</span>' : ''}</div>`,
    [22, 22],
    [11, 11]
  );
}

function FitBoundsController({ boundsCoords, recenterTrigger }) {
  const map = useMap();

  useEffect(() => {
    if (!boundsCoords || boundsCoords.length < 2) return;
    try {
      const bounds = L.latLngBounds(boundsCoords);
      map.fitBounds(bounds, { padding: [46, 46], maxZoom: 15, animate: true });
    } catch {
      // Ignore invalid bounds
    }
  }, [map, boundsCoords, recenterTrigger]);

  return null;
}

function CustomZoomControls({ onRecenter }) {
  const map = useMap();

  return (
    <div className="absolute top-3 right-3 z-[450] flex flex-col gap-1.5">
      <button
        type="button"
        onClick={() => map.zoomIn()}
        aria-label="Zoom in map"
        className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-800 shadow-sm hover:bg-slate-50 transition-colors"
      >
        <Plus className="h-4 w-4" />
      </button>
      <button
        type="button"
        onClick={() => map.zoomOut()}
        aria-label="Zoom out map"
        className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-800 shadow-sm hover:bg-slate-50 transition-colors"
      >
        <Minus className="h-4 w-4" />
      </button>
      <button
        type="button"
        onClick={onRecenter}
        aria-label="Fit route to map view"
        title="Fit route to view"
        className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-800 shadow-sm hover:bg-slate-50 transition-colors"
      >
        <LocateFixed className="h-4 w-4" />
      </button>
    </div>
  );
}

// Green is good, blue is moderate, amber means take extra care. No red on the safety colours.
const SEGMENT_COLORS = { Low: '#059669', Moderate: '#2563eb', Elevated: '#d97706' };

const ROUTE_COLORS = {
  safest: '#059669',
  balanced: '#0891b2',
  fastest: '#64748b',
  alt1: '#7c3aed',
  alt2: '#0d9488',
};

export default function MapView({
  source,
  destination,
  routes = [],
  selectedRouteId,
  onSelectRoute,
  facilities = [],
  livePosition = null,
  focusPoint = null,
  isDeviated = false,
  heightClass = 'h-[420px] lg:h-[600px]',
  showLegend = true,
  showFacilityFilters = true,
}) {
  const [recenterTick, setRecenterTick] = useState(0);
  const [visibleLayers, setVisibleLayers] = useState({
    police: true,
    hospital: true,
    transit: true,
    kiosk: true,
  });
  const [only24, setOnly24] = useState(false);

  const focusLat = focusPoint ? focusPoint[0] : null;
  const focusLon = focusPoint ? focusPoint[1] : null;
  const boundsCoords = useMemo(() => {
    // Used by the public tracking page: follow one point without needing a route.
    if (focusLat !== null && routes.length === 0) {
      return [[focusLat - 0.002, focusLon - 0.002], [focusLat + 0.002, focusLon + 0.002]];
    }
    const selected = routes.find((r) => r.id === selectedRouteId);
    if (selected?.waypoints?.length) {
      return selected.waypoints;
    }
    const allPoints = [];
    if (source?.coords) allPoints.push(source.coords);
    if (destination?.coords) allPoints.push(destination.coords);
    routes.forEach((r) => {
      if (r.waypoints) allPoints.push(...r.waypoints);
    });
    return allPoints.length >= 2 ? allPoints : [[12.9716, 77.5946], [12.9352, 77.6245]];
  }, [routes, selectedRouteId, source, destination, focusLat, focusLon]);

  const filteredFacilities = useMemo(
    () => facilities.filter((fac) => visibleLayers[fac.type] && (!only24 || fac.open24)),
    [facilities, visibleLayers, only24]
  );

  const toggleLayer = (type) => {
    setVisibleLayers((prev) => ({ ...prev, [type]: !prev[type] }));
  };

  const center = source?.coords || (focusLat !== null ? [focusLat, focusLon] : [12.9716, 77.5946]);

  return (
    <div className={`relative w-full overflow-hidden rounded-xl border border-slate-200 bg-slate-100 ${heightClass}`}>
      <MapContainer
        center={center}
        zoom={13}
        zoomControl={false}
        className="h-full w-full"
        scrollWheelZoom={true}
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />

        <FitBoundsController boundsCoords={boundsCoords} recenterTrigger={recenterTick} />
        <CustomZoomControls onRecenter={() => setRecenterTick((n) => n + 1)} />

        {routes.map((route) => {
          if (!Array.isArray(route.waypoints) || route.waypoints.length < 2) return null;
          const isSelected = route.id === selectedRouteId;
          const color = ROUTE_COLORS[route.type] || '#d97706';
          return (
            <React.Fragment key={route.id}>
              {isSelected ? (
                <Polyline
                  positions={route.waypoints}
                  pathOptions={{
                    color: '#ffffff',
                    weight: 9,
                    opacity: 0.85,
                  }}
                />
              ) : null}
              {isSelected && route.segments?.length
                ? route.segments
                    // Sample/demo segments have no map path, so only draw the ones that do.
                    .filter((seg) => Array.isArray(seg.path) && seg.path.length >= 2)
                    .map((seg, i) => (
                    <Polyline
                      key={`seg-${i}`}
                      positions={seg.path}
                      pathOptions={{ color: SEGMENT_COLORS[seg.risk] || color, weight: 7, opacity: 0.95 }}
                    >
                      <Popup className="sr-leaflet-popup">
                        <div className="space-y-0.5">
                          <p className="font-bold text-slate-900">{seg.name}</p>
                          <p className="text-xs text-slate-600">
                            Estimate {seg.score}/100 · {seg.risk} risk · {seg.lighting}
                          </p>
                          {(seg.notes || []).map((n) => (
                            <p key={n} className="text-xs text-slate-600">{n}</p>
                          ))}
                        </div>
                      </Popup>
                    </Polyline>
                  ))
                : null}
              <Polyline
                positions={route.waypoints}
                pathOptions={{
                  color,
                  weight: isSelected ? 5.5 : 3.5,
                  opacity: isSelected ? 0.96 : 0.55,
                  dashArray: !isSelected && route.type === 'fastest' ? '7 6' : undefined,
                }}
                eventHandlers={
                  onSelectRoute
                    ? {
                        click: () => onSelectRoute(route.id),
                      }
                    : undefined
                }
              >
                <Popup className="sr-leaflet-popup">
                  <div className="space-y-1">
                    <p className="font-bold text-slate-900">{route.name}</p>
                    <p className="text-xs text-slate-600">
                      Est. Safety Score: <strong>{route.estimatedSafetyScore}/100</strong>
                    </p>
                    <p className="text-xs text-slate-600">
                      {route.distanceKm} km · {route.durationMin} min
                    </p>
                  </div>
                </Popup>
              </Polyline>
            </React.Fragment>
          );
        })}

        {source?.coords ? (
          <Marker position={source.coords} icon={SOURCE_ICON}>
            <Popup className="sr-leaflet-popup">
              <div>
                <p className="text-xs font-semibold text-slate-500">Origin (A)</p>
                <p className="font-bold text-slate-900">{source.label}</p>
                {source.area ? <p className="text-xs text-slate-600">{source.area}</p> : null}
              </div>
            </Popup>
          </Marker>
        ) : null}

        {destination?.coords ? (
          <Marker position={destination.coords} icon={DEST_ICON}>
            <Popup className="sr-leaflet-popup">
              <div>
                <p className="text-xs font-semibold text-emerald-700">Destination (B)</p>
                <p className="font-bold text-slate-900">{destination.label}</p>
                {destination.area ? <p className="text-xs text-slate-600">{destination.area}</p> : null}
              </div>
            </Popup>
          </Marker>
        ) : null}

        {filteredFacilities.map((fac) => (
          <Marker key={fac.id} position={fac.coords} icon={getFacilityIcon(fac.type, fac.open24)}>
            <Popup className="sr-leaflet-popup">
              <div className="space-y-0.5">
                <p className="text-xs font-semibold text-slate-500">{fac.typeLabel}</p>
                <p className="font-bold text-slate-900">{fac.name}</p>
                <p className={`text-xs ${fac.open24 ? 'font-semibold text-amber-700' : 'text-slate-600'}`}>{fac.hours}</p>
                {fac.distanceText ? (
                  <p className="text-xs font-medium text-emerald-700">{fac.distanceText}</p>
                ) : null}
              </div>
            </Popup>
          </Marker>
        ))}

        {livePosition ? (
          <Marker position={livePosition} icon={isDeviated ? DEVIATION_GPS_ICON : LIVE_GPS_ICON}>
            <Popup className="sr-leaflet-popup">
              <div>
                <p className="text-xs font-semibold text-emerald-700">Simulated Live Position</p>
                <p className="text-xs text-slate-600">
                  {isDeviated
                    ? 'Deviation simulated from planned corridor'
                    : 'Moving along selected demo route'}
                </p>
              </div>
            </Popup>
          </Marker>
        ) : null}
      </MapContainer>

      {showFacilityFilters ? (
        <div className="absolute top-3 left-3 z-[450] flex flex-wrap gap-1.5 max-w-[calc(100%-64px)]">
          <button
            type="button"
            onClick={() => toggleLayer('police')}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium shadow-sm transition-colors ${
              visibleLayers.police
                ? 'border-slate-900 bg-slate-900 text-white'
                : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
            }`}
          >
            <Shield className="h-3.5 w-3.5" />
            Police
          </button>
          <button
            type="button"
            onClick={() => toggleLayer('hospital')}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium shadow-sm transition-colors ${
              visibleLayers.hospital
                ? 'border-cyan-700 bg-cyan-700 text-white'
                : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
            }`}
          >
            <Hospital className="h-3.5 w-3.5" />
            Hospitals
          </button>
          <button
            type="button"
            onClick={() => toggleLayer('transit')}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium shadow-sm transition-colors ${
              visibleLayers.transit
                ? 'border-blue-600 bg-blue-600 text-white'
                : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
            }`}
          >
            <TrainFront className="h-3.5 w-3.5" />
            Transit
          </button>
          <button
            type="button"
            onClick={() => toggleLayer('kiosk')}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium shadow-sm transition-colors ${
              visibleLayers.kiosk
                ? 'border-emerald-600 bg-emerald-600 text-white'
                : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
            }`}
          >
            <Store className="h-3.5 w-3.5" />
            Safe Kiosks
          </button>
          <button
            type="button"
            onClick={() => setOnly24((v) => !v)}
            aria-pressed={only24}
            title="Show only places tagged as open 24 hours on OpenStreetMap"
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium shadow-sm transition-colors ${
              only24
                ? 'border-amber-500 bg-amber-500 text-slate-900'
                : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
            }`}
          >
            Open 24/7 only
          </button>
        </div>
      ) : null}

      {showLegend ? (
        <div className="absolute bottom-3 left-3 z-[450] rounded-lg border border-slate-200 bg-white/95 backdrop-blur-sm px-3 py-2 shadow-sm">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-700">
            <span className="inline-flex items-center gap-1.5 font-medium">
              <span className="h-1.5 w-4 rounded-full bg-emerald-600" />
              Safety-Prioritized
            </span>
            <span className="inline-flex items-center gap-1.5 font-medium">
              <span className="h-1.5 w-4 rounded-full bg-cyan-600" />
              Balanced
            </span>
            <span className="inline-flex items-center gap-1.5 font-medium">
              <span className="h-0.5 w-4 border-t-2 border-dashed border-slate-500" />
              Fastest
            </span>
            <span className="inline-flex items-center gap-1.5 font-medium">
              <span className="h-1.5 w-4 rounded-full bg-violet-600" />
              Other options
            </span>
          </div>
          <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-slate-200 pt-1.5 text-xs text-slate-700">
            <span className="font-semibold">Selected route, by stretch:</span>
            <span className="inline-flex items-center gap-1.5"><span className="h-1.5 w-4 rounded-full bg-emerald-600" />Good</span>
            <span className="inline-flex items-center gap-1.5"><span className="h-1.5 w-4 rounded-full bg-blue-600" />Moderate</span>
            <span className="inline-flex items-center gap-1.5"><span className="h-1.5 w-4 rounded-full bg-amber-500" />Take care</span>
          </div>
        </div>
      ) : null}
    </div>
  );
}