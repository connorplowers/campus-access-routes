# Accessible Campus Routes (HWS prototype)

Step-free walking directions around Hobart and William Smith Colleges, built on OpenStreetMap data,
with live turn-by-turn navigation.

**Live site:** https://connorplowers.github.io/campus-access-routes/

## Run it

```bash
python3 -m http.server 8765
```

Then open http://localhost:8765.

### Live location

Browsers only share location with pages served over **https** (or from `localhost` on the same computer).
To use live directions on a phone, host the folder on an https site, such as GitHub Pages or Netlify.
Opening the page over plain `http://<your-computer's-ip>` from a phone will not get a location.

The app only asks for location when you tap ◎, choose "Your location", or press Start.

### Testing navigation at a desk

Add `?simulate` to the address, e.g. `http://localhost:8765/?simulate`. A fake position walks along the
current route at 3× walking speed. In the browser console, `sim.off = 60` pushes it 60 m off the route
to test rerouting.

## Home-screen app and offline mode

- **Icon and name:** `manifest.webmanifest` and the `icons/` folder make "Add to Home Screen" use the HWS GPS logo
  and the name "HWS GPS". `icons/logo-original.png` is the source logo; the other PNGs are full-bleed square copies
  (its white rounded corners filled with the logo's orange and green, since phones round icons themselves).
- **Offline:** `sw.js` (a service worker) saves the app, campus data, map libraries and the campus/downtown map on the
  first visit. With weak or no service the app still opens, shows the saved map and plans routes. A banner says
  "No service · Offline mode" and switches to "Back online" by itself when the connection returns (checked every
  30 s, every 8 s while offline). Change `VERSION` in `sw.js` if you add files the app needs offline.
- If a phone can't run the soft map style (no WebGL), the app uses plain OpenStreetMap tiles instead.

## Files

- `index.html`: the app (map, route finder, directions, live navigation, editor)
- `data/osm-raw.json`: OpenStreetMap download for campus and the walk downtown. Refresh it with `tools/download_osm.sh`
- `data/campus-graph.js`: walkway network built from it
- `tools/build_graph.py`: rebuilds the network: `python3 tools/build_graph.py data/osm-raw.json data/campus-graph.js`
- `tools/make_places.py` → `data/campus-places.json`: building names checked against the official HWS campus map
  (fixes wrong or outdated OpenStreetMap labels, names buildings OSM left unnamed, adds fields and quads, and lists
  offices inside each building so search finds them). Edit the script, run it, then rebuild the network.

## How it works

- **Route types:** "Route for" picks how you get around: manual wheelchair, power wheelchair or scooter, crutches or
  cane, walker or limited stamina, blind or low vision, or no mobility needs. Each one sets what to do about stairs,
  steep hills, rough ground, curbs without ramps and walking along streets: **Never** (the route can't use it),
  **Avoid if possible** (used only when it saves a lot of distance) or **Fine**. "Fine-tune" changes any of these.
  The choice is saved only in the browser. Definitions are in `PROFILES` in `index.html`.
- **Routing:** walkways are split into segments at every junction, and the cheapest way through them is found with the
  route type's rules applied. Routes go to user-marked accessible doors when a building has them, otherwise to the
  nearest path.
- **Preferred streets:** `PREFERRED_STREETS` in `tools/make_places.py` lists streets people choose because they're
  safer (South Main Street and Seneca Street for walking downtown). Routes favour them, and their separately mapped
  sidewalks are named after them. South Main Street's sidewalks have gaps in OpenStreetMap, so the street line itself
  is used to keep the route connected.
- **Facing direction:** a blue beam on your location dot shows which way the phone is pointing, from the compass
  (iPhone asks to allow "motion and orientation" on the first tap of Start or the location button). Without a compass
  reading it shows the direction you're walking.
- **Live directions:** each GPS fix is matched to the nearest point on the route. The banner shows the next turn and
  the distance to it, spoken directions announce each turn (mute with 🔊), and the screen is kept awake where the
  browser allows it. Three fixes in a row more than ~25 m from the route trigger a new route from where you are.
- **Background map:** [OpenFreeMap](https://openfreemap.org) (free, no account or API key) in its soft "Positron"
  style, warmed up with green lawns and a blue lake, or its "Dark" style in dark mode. The 🌙/☀️ map button switches between them and remembers the choice; until it is used, the app follows the device setting. Drawn with MapLibre GL through the
  maplibre-gl-leaflet plugin. If those can't load, the app falls back to standard OpenStreetMap tiles, toned down.
  Walkways are drawn in full only while editing the map; otherwise only marked problems (stairs, steep, curbs) show.
- **Colors:** the HWS palette lives in CSS variables at the top of `index.html` (`--hws-purple`, `--hobart-orange`,
  `--ws-green`). The values are close approximations; swap in the official brand values if you have them.

## Known gaps

- OpenStreetMap marks only 4 staircases and no entrances or curb ramps on campus. Use "Fix the map" to mark stairs,
  slopes, curbs without ramps and accessible doors. Edits are saved in the browser; use "Save to file" / "Load from file" to share them.
- There's no slope data yet.
- Building names come from the HWS campus map, but the background map tiles still show OpenStreetMap's labels,
  which are wrong for a few buildings (e.g. Bristol Gymnasium is labeled "Winn-Sealy Gymnasium" there).
- Phone GPS is typically accurate to 5–15 m outdoors and worse near tall buildings, so "Now" prompts can be early or late.
