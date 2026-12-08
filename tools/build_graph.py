"""Turn a raw OpenStreetMap (Overpass) download into the walking network the app uses.

Usage:  python3 tools/build_graph.py data/osm-raw.json data/campus-graph.js

Output is a JS file that sets window.CAMPUS = {nodes, segments, buildings}.
  nodes:     [[lat, lon], ...]                        every point on a walkway
  segments:  [{id, kind, name, nodes:[...], tags}]    walkway pieces between junctions
  buildings: [{id, name, outline:[[lat,lon]...], center:[lat,lon]}]
"""
import json
import os
import math
import sys
from collections import defaultdict

WALKABLE = {
    "footway", "path", "steps", "pedestrian", "living_street", "service",
    "residential", "track", "corridor", "unclassified", "tertiary", "cycleway",
    "secondary", "primary",   # main streets: walked on their sidewalks, e.g. downtown along Main and Seneca
}
NO_FOOT = {"no", "private"}
# Named buildings inside this box are included automatically. Outside it (downtown), only buildings
# listed in data/campus-places.json are, so shops and restaurants don't fill the search.
CAMPUS_BOX = (42.849, -76.996, 42.865, -76.976)   # south, west, north, east


def main(src, dst):
    elements = json.load(open(src))["elements"]
    coords = {e["id"]: (e["lat"], e["lon"]) for e in elements if e["type"] == "node"}
    ways = [e for e in elements if e["type"] == "way"]

    # Name corrections and street preferences (see tools/make_places.py).
    places_file = os.path.join(os.path.dirname(src), "campus-places.json")
    places = json.load(open(places_file)) if os.path.exists(places_file) else {}
    named_streets = set(places.get("sidewalk_names", []))

    walk_ways = []
    for w in ways:
        t = w.get("tags", {})
        # Highways (like South Main Street, NY 14) only count where the road itself is tagged with sidewalks;
        # elsewhere their sidewalks are mapped as separate paths.
        # A listed street (South Main Street) also counts: its separately mapped sidewalks have gaps in OSM,
        # so the street line stands in for them and keeps the route connected.
        highway_with_sidewalk = t.get("highway") == "trunk" and (
            t.get("sidewalk") in ("both", "left", "right", "yes") or t.get("name") in named_streets)
        if t.get("highway") not in WALKABLE and not highway_with_sidewalk:
            continue
        if t.get("foot") in NO_FOOT or t.get("access") in NO_FOOT and t.get("foot") not in ("yes", "designated"):
            continue
        if t.get("service") == "parking_aisle":
            continue
        walk_ways.append(w)

    # A node used by 2+ ways (or at a way's end) is a junction: segments are split there.
    use = defaultdict(int)
    for w in walk_ways:
        for i, n in enumerate(w["nodes"]):
            use[n] += 2 if i in (0, len(w["nodes"]) - 1) else 1

    node_index = {}
    nodes = []

    def idx(osm_id):
        if osm_id not in node_index:
            node_index[osm_id] = len(nodes)
            lat, lon = coords[osm_id]
            nodes.append([round(lat, 7), round(lon, 7)])
        return node_index[osm_id]

    keep_tags = ("surface", "incline", "wheelchair", "kerb", "width", "smoothness",
                 "footway", "sidewalk", "covered", "tunnel", "bridge", "step_count")
    segments = []
    for w in walk_ways:
        t = w.get("tags", {})
        ids = [n for n in w["nodes"] if n in coords]
        start = 0
        for i in range(1, len(ids)):
            if use[ids[i]] >= 2 or i == len(ids) - 1:
                piece = ids[start:i + 1]
                if len(piece) >= 2:
                    segments.append({
                        # way id + first node id: stays the same when the data is re-downloaded,
                        # so edits saved against it keep working.
                        "id": f"{w['id']}:{piece[0]}",
                        "kind": t["highway"],
                        "name": t.get("name", ""),
                        "nodes": [idx(n) for n in piece],
                        "tags": {k: t[k] for k in keep_tags if k in t},
                    })
                start = i

    names, hide = places.get("names", {}), set(places.get("hide", []))
    also, keywords = places.get("also", {}), places.get("keywords", {})

    # Sidewalks mapped as separate paths have no street name. Give the ones running alongside a listed street that
    # street's name, so routes can prefer it and directions can say "onto South Main Street".
    kx, ky = math.cos(math.radians(42.857)) * 111320, 110540
    to_xy = lambda p: (p[1] * kx, p[0] * ky)
    street_lines = [[to_xy(coords[n]) for n in w["nodes"] if n in coords] for w in ways
                    if w.get("tags", {}).get("name") in named_streets and "highway" in w.get("tags", {})]
    street_names = [w["tags"]["name"] for w in ways
                    if w.get("tags", {}).get("name") in named_streets and "highway" in w.get("tags", {})]

    def along_street(seg):
        a, b = to_xy(nodes[seg["nodes"][0]]), to_xy(nodes[seg["nodes"][-1]])
        if math.hypot(b[0] - a[0], b[1] - a[1]) < 5:
            return None
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        for line, name in zip(street_lines, street_names):
            for p, q in zip(line, line[1:]):
                dx, dy = q[0] - p[0], q[1] - p[1]
                L2 = dx * dx + dy * dy
                if not L2:
                    continue
                t_ = max(0, min(1, ((mid[0] - p[0]) * dx + (mid[1] - p[1]) * dy) / L2))
                d = math.hypot(mid[0] - p[0] - t_ * dx, mid[1] - p[1] - t_ * dy)
                diff = abs((ang - math.atan2(dy, dx) + math.pi / 2) % math.pi - math.pi / 2)
                if d <= 25 and diff <= math.radians(30):
                    return name
        return None

    named = 0
    for seg in segments:
        if seg["kind"] == "footway" and not seg["name"] and seg["tags"].get("footway") in ("sidewalk", None):
            n = along_street(seg)
            if n:
                seg["name"], named = n, named + 1

    buildings = []
    for w in ways:
        t = w.get("tags", {})
        wid = str(w["id"])
        name = names.get(wid) or t.get("name")
        if "building" not in t or not name or t.get("name") in hide:
            continue
        outline = [coords[n] for n in w["nodes"] if n in coords]
        if len(outline) < 3:
            continue
        lat = sum(p[0] for p in outline) / len(outline)
        lon = sum(p[1] for p in outline) / len(outline)
        s, w_, n, e = CAMPUS_BOX
        if wid not in names and not (s <= lat <= n and w_ <= lon <= e):
            continue
        buildings.append({
            "id": f"w{w['id']}",
            "name": name,
            "also": also.get(wid, []),
            "keywords": keywords.get(wid, ""),
            "outline": [[round(a, 7), round(b, 7)] for a, b in outline],
            "center": [round(lat, 7), round(lon, 7)],
            "wheelchair": t.get("wheelchair", ""),
            "offCampus": not (s <= lat <= n and w_ <= lon <= e),
        })
    # Fields and open spaces: a point, given a small square outline so routing can reach it.
    for i, pt in enumerate(places.get("points", [])):
        la, lo, r = pt["lat"], pt["lon"], 0.00008
        buildings.append({
            "id": "p" + pt["name"].lower().replace(" ", "-").replace(".", ""), "name": pt["name"], "also": [], "keywords": "", "point": True,
            "outline": [[la - r, lo - r], [la - r, lo + r], [la + r, lo + r], [la + r, lo - r], [la - r, lo - r]],
            "center": [la, lo], "wheelchair": "",
        })
    buildings.sort(key=lambda b: b["name"].lower())

    # Entrance nodes, if anyone has mapped them.
    entrances = []
    for e in elements:
        t = e.get("tags", {})
        if e["type"] == "node" and "entrance" in t:
            entrances.append({"lat": e["lat"], "lon": e["lon"],
                              "wheelchair": t.get("wheelchair", ""), "kind": t["entrance"]})

    data = {"nodes": nodes, "segments": segments, "buildings": buildings, "entrances": entrances,
            "preferred": places.get("preferred_streets", []),
            "source": "OpenStreetMap contributors, ODbL"}
    with open(dst, "w") as f:
        f.write("// Generated by tools/build_graph.py from OpenStreetMap data (ODbL). Do not edit by hand.\n")
        f.write("window.CAMPUS = ")
        json.dump(data, f, separators=(",", ":"))
        f.write(";\n")
    print(f"{len(nodes)} nodes, {len(segments)} segments, {len(buildings)} buildings, "
          f"{len(entrances)} entrances, steps={sum(s['kind'] == 'steps' for s in segments)}, "
          f"sidewalks named={named}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
