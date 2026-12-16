import { useEffect, useMemo, type ReactNode } from "react";
import { GeoJSON, MapContainer, Marker, Polyline, TileLayer, useMap, useMapEvents, CircleMarker, Tooltip } from "react-leaflet";
import L from "leaflet";
import "leaflet.markercluster";
import "leaflet.markercluster/dist/MarkerCluster.css";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";

export const BATHINDA_CENTER: [number, number] = [30.211, 74.945];

export type MapPoint = { id: string; lat: number; lng: number; color: string; title: string; html?: string; onClick?: () => void; radius?: number };

type WardFC = GeoJSON.FeatureCollection<GeoJSON.Geometry, { number: number; name: string; boundary_source: string; is_demo: boolean }>;

export function useWardGeo() {
  return useQuery({ queryKey: ["gis", "wards"], queryFn: () => api<WardFC>("/gis/wards"), staleTime: 3600_000 });
}

function ClusterLayer({ points }: { points: MapPoint[] }) {
  const map = useMap();
  useEffect(() => {
    const group = L.markerClusterGroup({
      showCoverageOnHover: false,
      maxClusterRadius: 42,
      iconCreateFunction: (c) => {
        const n = c.getChildCount();
        const s = n < 10 ? 30 : n < 50 ? 36 : 44;
        return L.divIcon({ html: `<div class="b360-cluster" style="width:${s}px;height:${s}px">${n}</div>`, className: "", iconSize: [s, s] });
      },
    });
    for (const p of points) {
      const r = p.radius ?? 7;
      const icon = L.divIcon({ className: "", html: `<div class="b360-pin" style="width:${r * 2}px;height:${r * 2}px;background:${p.color}"></div>`, iconSize: [r * 2, r * 2], iconAnchor: [r, r] });
      const m = L.marker([p.lat, p.lng], { icon, title: p.title, keyboard: true });
      if (p.html) m.bindPopup(p.html, { maxWidth: 280 });
      if (p.onClick) m.on("click", p.onClick);
      group.addLayer(m);
    }
    map.addLayer(group);
    return () => {
      map.removeLayer(group);
    };
  }, [map, points]);
  return null;
}

function FocusWard({ fc, number }: { fc?: WardFC; number?: number }) {
  const map = useMap();
  useEffect(() => {
    const f = fc?.features.find((x) => x.properties.number === number);
    if (f) map.fitBounds(L.geoJSON(f).getBounds(), { padding: [24, 24] });
  }, [fc, number, map]);
  return null;
}

function ClickPicker({ onPick }: { onPick: (lat: number, lng: number) => void }) {
  useMapEvents({ click: (e) => onPick(e.latlng.lat, e.latlng.lng) });
  return null;
}

function FlyTo({ center }: { center?: [number, number] | null }) {
  const map = useMap();
  useEffect(() => {
    if (center) map.flyTo(center, Math.max(map.getZoom(), 15), { duration: 0.6 });
  }, [center, map]);
  return null;
}

const pinIcon = L.divIcon({
  className: "",
  html: `<svg width="30" height="40" viewBox="0 0 30 40"><path d="M15 39s13-13.2 13-23A13 13 0 0 0 2 16c0 9.8 13 23 13 23z" fill="#2456d6" stroke="#fff" stroke-width="2"/><circle cx="15" cy="16" r="5" fill="#fff"/></svg>`,
  iconSize: [30, 40],
  iconAnchor: [15, 39],
});

export function MapView({
  points = [], cluster = true, showWards = true, pick, picked, height = 480, children, lines = [], wardFill, wardLabel, onWardClick, focusWard,
}: {
  points?: MapPoint[];
  cluster?: boolean;
  showWards?: boolean;
  pick?: (lat: number, lng: number) => void;
  picked?: [number, number] | null;
  height?: number | string;
  children?: ReactNode;
  lines?: { id: string; coords: [number, number][]; color: string; label: string }[];
  wardFill?: (wardNumber: number) => string | undefined;
  wardLabel?: (wardNumber: number) => string | undefined;
  onWardClick?: (wardNumber: number) => void;
  focusWard?: number;
}) {
  const wards = useWardGeo();
  const wardStyle = useMemo(
    () => (f?: GeoJSON.Feature) => {
      const n = (f?.properties as { number?: number })?.number ?? 0;
      const fill = wardFill?.(n);
      return { color: "#43598b", weight: 1.2, dashArray: "4 4", fillColor: fill ?? "#43598b", fillOpacity: fill ? 0.6 : 0.03 };
    },
    [wardFill],
  );
  return (
    <div className="relative overflow-hidden rounded-xl border border-slate-200" style={{ height }}>
      <MapContainer center={BATHINDA_CENTER} zoom={13} scrollWheelZoom className="h-full w-full" attributionControl>
        <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" maxZoom={19} />
        {showWards && wards.data && (
          <GeoJSON key={wardFill || wardLabel ? JSON.stringify(wards.data.features.map((f) => [wardFill?.(f.properties.number), wardLabel?.(f.properties.number)])) : "w"} data={wards.data} style={wardStyle}
            onEachFeature={(f, layer) => {
              const extra = wardLabel?.(f.properties.number);
              layer.bindTooltip(`<strong>${f.properties.name}</strong>${extra ? `<br/>${extra}` : ""}${f.properties.boundary_source === "DEMO" ? "<br/><span style=\"color:#92400e\">DEMO boundary</span>" : ""}`, { sticky: true });
              if (onWardClick) layer.on("click", () => onWardClick(f.properties.number));
            }} />
        )}
        {lines.map((l) => (
          <Polyline key={l.id} positions={l.coords} pathOptions={{ color: l.color, weight: 3, opacity: 0.85 }}>
            <Tooltip sticky>{l.label}</Tooltip>
          </Polyline>
        ))}
        {cluster ? <ClusterLayer points={points} /> : points.map((p) => (
          <CircleMarker key={p.id} center={[p.lat, p.lng]} radius={p.radius ?? 7} pathOptions={{ color: "#fff", weight: 2, fillColor: p.color, fillOpacity: 1 }} eventHandlers={p.onClick ? { click: p.onClick } : undefined}>
            <Tooltip>{p.title}</Tooltip>
          </CircleMarker>
        ))}
        {focusWard != null && <FocusWard fc={wards.data} number={focusWard} />}
        {pick && <ClickPicker onPick={pick} />}
        {picked && <Marker position={picked} icon={pinIcon} />}
        <FlyTo center={picked} />
        {children}
      </MapContainer>
      {showWards && (
        <div className="pointer-events-none absolute bottom-6 left-3 z-[500] rounded-md border border-amber-300 bg-amber-50/95 px-2 py-1 text-[11px] font-medium text-amber-900 shadow-sm">
          Ward boundaries: DEMO grid — not official
        </div>
      )}
    </div>
  );
}
