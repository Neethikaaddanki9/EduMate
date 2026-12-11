"""Smart Campus Navigation graph routing (Dijkstra shortest & step-free accessible routes)."""

from __future__ import annotations

import heapq
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models import CampusLocation, CampusPath, SystemSetting

CAMPUS_CATEGORIES = [
    "Academic Block",
    "Classroom",
    "Laboratory",
    "Library",
    "Principal Office",
    "Administrative Office",
    "Department",
    "Canteen",
    "Auditorium",
    "Parking",
    "Hostel",
    "Emergency Facility",
]


def get_campus_config(db: Session) -> dict[str, Any]:
    rows = {
        r.key: r.value
        for r in db.query(SystemSetting)
        .filter(
            SystemSetting.key.in_([
                "campus_map_mode",
                "campus_map_title",
                "campus_map_image",
                "external_map_provider",
            ])
        )
        .all()
    }
    mode = rows.get("campus_map_mode", "sample")
    img = rows.get("campus_map_image", "")
    return {
        "map_mode": mode,
        "is_sample_data": (mode != "verified"),
        "map_title": rows.get("campus_map_title", "Sample Campus Map (Demo Layout)"),
        "map_image_url": f"/api/campus/map-image" if img else None,
        "has_custom_image": bool(img),
        "external_map_provider": rows.get("external_map_provider", ""),
    }


def _dijkstra(
    locations: dict[int, CampusLocation],
    paths: list[CampusPath],
    start_id: int,
    end_id: int,
    accessible_only: bool,
) -> Optional[dict[str, Any]]:
    if start_id not in locations or end_id not in locations:
        return None
    if start_id == end_id:
        loc = locations[start_id]
        return {
            "found": True,
            "total_distance_meters": 0.0,
            "estimated_walk_minutes": 0.0,
            "is_fully_accessible": loc.is_accessible,
            "waypoints": [_serialize_loc(loc)],
            "segments": [],
        }

    adj: dict[int, list[tuple[int, CampusPath]]] = {lid: [] for lid in locations}
    for p in paths:
        if accessible_only and not p.is_accessible:
            continue
        if p.from_location_id in adj and p.to_location_id in adj:
            adj[p.from_location_id].append((p.to_location_id, p))
            adj[p.to_location_id].append((p.from_location_id, p))

    dist: dict[int, float] = {start_id: 0.0}
    prev: dict[int, tuple[int, CampusPath]] = {}
    pq: list[tuple[float, int]] = [(0.0, start_id)]
    visited: set[int] = set()

    while pq:
        d, u = heapq.heappop(pq)
        if u in visited:
            continue
        visited.add(u)
        if u == end_id:
            break
        for v, edge in adj.get(u, []):
            nd = d + float(edge.distance_meters)
            if nd < dist.get(v, float("inf")):
                dist[v] = nd
                prev[v] = (u, edge)
                heapq.heappush(pq, (nd, v))

    if end_id not in dist:
        return None

    node_chain: list[int] = []
    edge_chain: list[tuple[int, int, CampusPath]] = []
    cur = end_id
    while cur != start_id:
        node_chain.append(cur)
        u, edge = prev[cur]
        edge_chain.append((u, cur, edge))
        cur = u
    node_chain.append(start_id)
    node_chain.reverse()
    edge_chain.reverse()

    total_m = round(dist[end_id], 1)
    speed_mps = 0.9 if accessible_only else 1.25
    walk_mins = round(max(0.5, total_m / (speed_mps * 60.0)), 1)
    fully_acc = all(edge.is_accessible for _, _, edge in edge_chain) and all(
        locations[nid].is_accessible for nid in node_chain
    )

    segments = []
    for u, v, edge in edge_chain:
        segments.append({
            "from_id": u,
            "from_name": locations[u].name,
            "to_id": v,
            "to_name": locations[v].name,
            "distance_meters": round(edge.distance_meters, 1),
            "is_accessible": edge.is_accessible,
            "path_note": edge.path_note or ("Step-free accessible path" if edge.is_accessible else "Includes stairs"),
        })

    return {
        "found": True,
        "total_distance_meters": total_m,
        "estimated_walk_minutes": walk_mins,
        "is_fully_accessible": fully_acc,
        "waypoints": [_serialize_loc(locations[nid]) for nid in node_chain],
        "segments": segments,
    }


def _serialize_loc(loc: CampusLocation) -> dict[str, Any]:
    return {
        "id": loc.id,
        "name": loc.name,
        "code": loc.code,
        "category": loc.category,
        "building_floor": loc.building_floor,
        "x_pct": loc.x_pct,
        "y_pct": loc.y_pct,
        "latitude": loc.latitude,
        "longitude": loc.longitude,
        "is_accessible": loc.is_accessible,
        "has_elevator": loc.has_elevator,
        "has_ramp": loc.has_ramp,
        "description": loc.description,
        "contact_info": loc.contact_info,
        "is_sample": loc.is_sample,
    }


def build_external_map_url(
    start: CampusLocation,
    dest: CampusLocation,
    provider: str,
) -> Optional[str]:
    """Generate external directions URL ONLY when provider is configured and real GPS coordinates exist."""
    if not provider:
        return None
    if dest.latitude is None or dest.longitude is None:
        return None
    if provider == "google_maps":
        if start.latitude is not None and start.longitude is not None:
            return f"https://www.google.com/maps/dir/?api=1&origin={start.latitude},{start.longitude}&destination={dest.latitude},{dest.longitude}&travelmode=walking"
        return f"https://www.google.com/maps/search/?api=1&query={dest.latitude},{dest.longitude}"
    if provider == "openstreetmap":
        if start.latitude is not None and start.longitude is not None:
            return f"https://www.openstreetmap.org/directions?engine=fossgis_osrm_foot&route={start.latitude}%2C{start.longitude}%3B{dest.latitude}%2C{dest.longitude}"
        return f"https://www.openstreetmap.org/?mlat={dest.latitude}&mlon={dest.longitude}#map=18/{dest.latitude}/{dest.longitude}"
    return None


def find_campus_route(
    db: Session,
    from_id: int,
    to_id: int,
    accessible_only: bool = False,
) -> dict[str, Any]:
    locs = {l.id: l for l in db.query(CampusLocation).all()}
    paths = db.query(CampusPath).all()
    cfg = get_campus_config(db)

    if from_id not in locs or to_id not in locs:
        return {"found": False, "error": "Selected start or destination location was not found."}

    shortest = _dijkstra(locs, paths, from_id, to_id, accessible_only=False)
    accessible = _dijkstra(locs, paths, from_id, to_id, accessible_only=True)
    primary = accessible if accessible_only else shortest

    ext_url = build_external_map_url(locs[from_id], locs[to_id], cfg.get("external_map_provider", ""))

    if not primary:
        reason = (
            "No step-free accessible route connects these locations in the current map data."
            if accessible_only
            else "No path connects the selected locations in the current map data."
        )
        return {
            "found": False,
            "accessible_only": accessible_only,
            "is_sample_data": cfg["is_sample_data"],
            "error": reason,
            "shortest_available": shortest is not None,
            "external_map_url": ext_url,
        }

    return {
        **primary,
        "accessible_only": accessible_only,
        "is_sample_data": cfg["is_sample_data"],
        "external_map_url": ext_url,
        "alternatives": {
            "shortest_distance_m": shortest["total_distance_meters"] if shortest else None,
            "accessible_distance_m": accessible["total_distance_meters"] if accessible else None,
            "accessible_route_available": accessible is not None,
        },
    }
