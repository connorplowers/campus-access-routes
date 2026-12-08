#!/bin/sh
# Download OpenStreetMap data for campus and the walk downtown (to the Smith Opera House).
# Then rebuild:  python3 tools/build_graph.py data/osm-raw.json data/campus-graph.js
set -e
cd "$(dirname "$0")/.."
BBOX="42.849,-76.996,42.871,-76.976"   # south,west,north,east
Q="[out:json][timeout:90];
(
 way[\"highway\"~\"^(footway|path|steps|pedestrian|service|living_street|residential|cycleway|track|corridor|elevator|unclassified|tertiary|secondary|primary|trunk)$\"]($BBOX);
 way[\"building\"]($BBOX);
 node[\"entrance\"]($BBOX);
);
out body; >; out skel qt;"
curl -sf -A "campus-access-routes (github.com/connorplowers/campus-access-routes)" \
  --data-urlencode "data=$Q" https://overpass-api.de/api/interpreter -o data/osm-raw.json.new
mv data/osm-raw.json.new data/osm-raw.json
echo "Saved data/osm-raw.json"
