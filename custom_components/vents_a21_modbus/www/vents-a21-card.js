/**
 * Vents A21 card for Home Assistant dashboards.
 *
 * One file with no dependencies and no build step. It draws the unit as an
 * air-flow scheme in a house and lets the speed and the target temperature
 * be stepped. All it needs is the `hass` object Home Assistant hands to
 * every card: it finds the unit's entities by their translation keys, so
 * renaming an entity does not break it.
 *
 * The functions marked `export` are pure and are what the tests reach. The
 * drawing itself is exported too: scripts/build_card.mjs makes the README's
 * picture from it. A browser loading the module ignores the exports.
 */

const DOMAIN = "vents_a21_modbus";
const CARD = "vents-a21-card";

export const TEXT = {
  en: {
    outdoor: "Outdoor", supply: "Supply", extract: "Extract", exhaust: "Exhaust",
    recovery: "heat recovery", bypass: "bypass", heater: "heater", rpm: "rpm",
    standby: "Standby", heating: "Heating", cooling: "Cooling", ventilation: "Ventilation",
    boost: "Boost", fireplace: "fireplace",
    slower: "Lower speed", faster: "Higher speed", cooler: "Lower temperature", warmer: "Higher temperature",
    filters: "filters", timer: "Timer", history: "Open history",
    scheme: "Air flow through the unit", device: "Open the device page",
    unit: "Unit", title: "Name on the card",
  },
  uk: {
    outdoor: "Вулиця", supply: "Приплив", extract: "Витяжка", exhaust: "Викид",
    recovery: "рекуперація", bypass: "байпас", heater: "нагрівач", rpm: "об/хв",
    standby: "Очікування", heating: "Нагрів", cooling: "Охолодження", ventilation: "Вентиляція",
    boost: "Boost", fireplace: "камін",
    slower: "Менша швидкість", faster: "Більша швидкість", cooler: "Нижча температура", warmer: "Вища температура",
    filters: "фільтри", timer: "Таймер", history: "Відкрити історію",
    scheme: "Рух повітря крізь установку", device: "Відкрити сторінку пристрою",
    unit: "Установка", title: "Назва на картці",
  },
};

/* Air temperature to colour: cold blue, room-neutral grey, warm amber. */
const STOPS = [[-15, "#2c5fc9"], [0, "#3f8fe0"], [10, "#7fb2d6"], [17, "#a9aeaa"], [23, "#f2a33c"], [32, "#e0552b"]];
const toLinear = (c) => { c /= 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
const fromLinear = (c) => {
  const v = c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055;
  return Math.round(Math.min(1, Math.max(0, v)) * 255);
};
const hexToLab = (hex) => {
  const n = parseInt(hex.slice(1), 16);
  const r = toLinear(n >> 16), g = toLinear((n >> 8) & 255), b = toLinear(n & 255);
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  return [
    0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  ];
};
const labToHex = ([L, a, b]) => {
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3;
  const m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3;
  const s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
  const rgb = [
    4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
    -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
  ];
  return "#" + rgb.map((v) => fromLinear(v).toString(16).padStart(2, "0")).join("");
};
const LAB_STOPS = STOPS.map(([t, hex]) => [t, hexToLab(hex)]);
export function temperatureColor(t) {
  if (t === null) return "var(--vc-idle)";
  if (t <= LAB_STOPS[0][0]) return STOPS[0][1];
  for (let i = 1; i < LAB_STOPS.length; i++) {
    const [t1, c1] = LAB_STOPS[i];
    if (t <= t1) {
      const [t0, c0] = LAB_STOPS[i - 1];
      const k = (t - t0) / (t1 - t0);
      return labToHex(c0.map((v, j) => v + (c1[j] - v) * k));
    }
  }
  return STOPS[STOPS.length - 1][1];
}

/* How fast the air is drawn to move, in drawing units a second, for a fan
   running at `percent`. The dots in the ducts and the spiral of the fan
   both go by it, so the air keeps one pace all along a duct. */
export const airSpeed = (percent) => 14 + 0.6 * percent;
export const DOT_GAP = 16;

/* Both streams cross in the middle of the exchanger core. */
const FRESH = "M14,70 H140 Q152,70 160,78 L240,158 Q248,166 260,166 H378";
const STALE = "M386,70 H260 Q248,70 240,78 L160,158 Q152,166 140,166 H22";
const CORE = "M200,72 L246,118 L200,164 L154,118 Z";
/* The fan as a screw seen from the side: a spiral about the duct's axis.
   The strands in front are drawn strong and the ones behind faint, and the
   whole spiral runs the way the air goes. One turn is PITCH wide. */
export const PITCH = 10;
const turns = [-3, -2, -1, 0, 1, 2].map((k) => k * PITCH);
const screw =
  turns.map((x) => `<path class="behind" d="M${x + 5},-9 C${x + 6.8},-9 ${x + 8.2},9 ${x + 10},9"/>`).join("") +
  turns.map((x) => `<path class="front" d="M${x},9 C${x + 1.8},9 ${x + 3.2},-9 ${x + 5},-9"/>`).join("");
const hatch = [-33, -22, -11, 11, 22, 33].map((d) =>
  `<line x1="120" y1="${38 + d}" x2="280" y2="${198 + d}"/><line x1="120" y1="${198 + d}" x2="280" y2="${38 + d}"/>`
).join("");
const tap = (key, x, y, w, h, body) =>
  `<g class="tap" data-key="${key}" role="button" tabindex="0"><rect class="hit" x="${x}" y="${y}" width="${w}" height="${h}" rx="6"/>${body}</g>`;
/* `toward` is 1 for air moving right and -1 for air moving left, which
   mirrors the screw and with it the way the spiral runs. */
const fan = (key, cx, toward) =>
  tap(key, cx - 22, 148, 44, 36,
    `<rect class="fan-case" x="${cx - 20}" y="152.5" width="40" height="27" rx="4"/>
     <g transform="translate(${cx} 166) scale(${toward} 1)"><g class="rotor" data-rotor="${key}" clip-path="url(#fan-clip)">
       <path class="shaft" d="M-19,0 H19"/><g class="screw">${screw}</g></g></g>`);
/* A round button: minus for less, plus for more. */
const press = (act, cx, cy) =>
  `<g class="btn" data-act="${act}" role="button" tabindex="0">
     <circle class="hit" cx="${cx}" cy="${cy}" r="13.5"/><circle class="btn-face" cx="${cx}" cy="${cy}" r="10"/>
     <path d="M${cx - 4.5},${cy} H${cx + 4.5}${act === "faster" || act === "warmer" ? ` M${cx},${cy - 4.5} V${cy + 4.5}` : ""}"/></g>`;
const filter = (x) =>
  `<g class="filter" data-filter><rect x="${x}" y="57" width="9" height="26" rx="2"/>
   <path d="M${x + 3},60 V80 M${x + 6},60 V80"/></g>`;

export const TEMPLATE = `
<style>
:host {
  display: block;
  --vc-bg: var(--ha-card-background, var(--card-background-color, #fff));
  --vc-fg: var(--primary-text-color, #212121);
  --vc-muted: var(--secondary-text-color, #727272);
  --vc-line: var(--divider-color, rgba(0, 0, 0, 0.12));
  --vc-accent: var(--primary-color, #03a9f4);
  --vc-err: var(--error-color, #db4437);
  --vc-warn: var(--warning-color, #f59e0b);
  --vc-ok: var(--success-color, #43a047);
  --vc-heat: #e0402f;
  --vc-cool: #3f8fe0;
  --vc-idle: #a9aeaa;
  --vc-home: #eea43c;
}
.card {
  color: var(--vc-fg);
  padding: 14px 16px 12px; display: flex; flex-direction: column; gap: 8px;
  font-family: var(--ha-font-family-body, Roboto, "Helvetica Neue", Arial, sans-serif);
  font-variant-numeric: tabular-nums;
}
/* Outside Home Assistant there is no ha-card to draw the ground and the border. */
div.card {
  background: var(--vc-bg);
  border: 1px solid var(--vc-line); border-radius: var(--ha-card-border-radius, 12px);
}
[hidden] { display: none !important; }
button { font: inherit; color: inherit; background: none; border: 0; padding: 0; margin: 0; cursor: pointer; text-align: left; }
button:focus-visible { outline: 2px solid var(--vc-accent); outline-offset: 3px; border-radius: 6px; }

svg { display: block; width: 100%; height: auto; overflow: visible; }
text { fill: var(--vc-fg); }
/* The name is a heading, not one more reading: heavier than any of them. */
.name { font-size: 15px; font-weight: 700; }
/* The speed is the card's one heavy figure. A percentage, shown when the
   speed is set freely, is longer and so set smaller. */
.speed { font-size: 32px; font-weight: 700; dominant-baseline: central; }
.speed.wide { font-size: 20px; }
.tap:hover .speed { fill: var(--vc-accent); }
.btn { cursor: pointer; outline: none; }
.btn-face { fill: var(--vc-bg); stroke: var(--vc-muted); stroke-width: 1.3; }
.btn path { fill: none; stroke: var(--vc-fg); stroke-width: 1.8; stroke-linecap: round; }
.btn:hover .btn-face, .btn:focus-visible .btn-face { stroke: var(--vc-accent); stroke-width: 2; }
.btn:active .btn-face { fill: color-mix(in srgb, var(--vc-accent) 24%, var(--vc-bg)); }
.btn[aria-disabled="true"] { opacity: 0.3; pointer-events: none; }
.state { font-size: 12px; fill: var(--vc-muted); }
.state-dot { font-size: 10px; fill: var(--vc-tone, var(--vc-muted)); }
.tap:hover .state { fill: var(--vc-fg); }
.tap:hover .name { fill: var(--vc-accent); }
.val { font-size: 24px; }
.cap { font-size: 12px; fill: var(--vc-muted); }
.mini { font-size: 13px; font-weight: 500; }
.unit { font-size: 10.5px; fill: var(--vc-muted); }
.core-val { font-size: 20px; font-weight: 500; }
.core-cap { font-size: 9.5px; fill: var(--vc-muted); }
.core-val, .core-cap { paint-order: stroke; stroke: var(--vc-bg); stroke-width: 5px; stroke-linejoin: round; }

/* The house: everything right of its wall is indoors. */
.house-body { fill: var(--vc-home); fill-opacity: 0.15; }
.house-roof { fill: none; stroke: var(--vc-muted); stroke-opacity: 0.6; stroke-width: 6; stroke-linecap: round; stroke-linejoin: round; }

.duct { fill: none; stroke-width: 12; stroke-linecap: round; stroke-linejoin: round; }
.flow {
  fill: none; stroke: rgba(255, 255, 255, 0.92); stroke-width: 3.6; stroke-linecap: round;
  stroke-dasharray: 0.1 15.9; animation: vc-flow var(--vc-flow, 1s) linear infinite;
}
.flow[data-still] { opacity: 0; animation: none; }
@keyframes vc-flow { to { stroke-dashoffset: -16; } }

/* Not quite opaque: the two streams show faintly where they cross inside. */
.core-fill { fill: var(--vc-bg); fill-opacity: 0.74; }
.core-edge { fill: none; stroke: var(--vc-muted); stroke-width: 1.5; stroke-linejoin: round; }
.hatch line { stroke: var(--vc-muted); stroke-width: 1; opacity: 0.32; }

.fan-case { fill: var(--vc-bg); stroke: var(--vc-muted); stroke-width: 1.5; }
.rotor { fill: none; stroke: var(--vc-fg); stroke-linecap: round; }
.rotor[data-still] { stroke: var(--vc-muted); }
.shaft { stroke-width: 1.3; stroke-opacity: 0.55; }
.front { stroke-width: 2.3; }
.behind { stroke-width: 1.3; stroke-opacity: 0.32; }
/* Sliding the spiral by one turn looks exactly like the screw turning once. */
.screw { animation: vc-screw var(--vc-screw, 1s) linear infinite; }
.rotor[data-still] .screw { animation: none; }
@keyframes vc-screw { to { transform: translateX(10px); } }

.filter rect { fill: var(--vc-bg); stroke: var(--vc-muted); stroke-width: 1.3; }
.filter path { fill: none; stroke: var(--vc-muted); stroke-width: 1; }
.filter[data-dirty] rect { stroke: var(--vc-warn); stroke-width: 2; }
.filter[data-dirty] path { stroke: var(--vc-warn); }

/* The heater is drawn only while it heats: red, with a glow that breathes,
   brighter the harder the heater works. */
.coil { fill: none; stroke: var(--vc-heat); stroke-width: 2.6; stroke-linejoin: round; stroke-linecap: round; }
.coil-glow { fill: none; stroke: #ffb3a1; stroke-width: 1.8; stroke-linejoin: round; stroke-linecap: round;
  filter: drop-shadow(0 0 4px var(--vc-heat)); opacity: var(--vc-heater, 0);
  animation: vc-pulse 1.1s ease-in-out infinite alternate; }
@keyframes vc-pulse { from { opacity: 0.08; } to { opacity: var(--vc-heater, 0); } }

.tap { cursor: pointer; outline: none; }
.hit { fill: transparent; stroke: transparent; stroke-width: 1.5; }
.tap:hover .val, .tap:hover .mini, .tap:hover .core-val, .tap:hover .unit, .tap:hover .core-cap { fill: var(--vc-accent); }
.tap:hover .fan-case, .tap:hover .coil { stroke: var(--vc-accent); }
.tap:focus-visible .hit { stroke: var(--vc-accent); }

.alert {
  display: flex; gap: 9px; align-items: flex-start; width: 100%; box-sizing: border-box;
  padding: 9px 11px; border-radius: 8px; font-size: 14px; line-height: 1.35;
  background: color-mix(in srgb, var(--vc-sev) 15%, transparent);
}
.alert svg { width: 18px; height: 18px; flex: none; margin-top: 1px; }
.alert path { fill: var(--vc-sev); }
.facts { display: flex; flex-wrap: wrap; gap: 6px 26px; border-top: 1px solid var(--vc-line); padding-top: 10px; }
.fact { display: flex; flex-direction: column; }
.fact span:first-child { font-size: 12px; color: var(--vc-muted); }
.fact span:last-child { font-size: 14px; font-weight: 500; }
.fact:hover span:last-child { color: var(--vc-accent); }
.tap[data-tone="warn"] .mini { fill: var(--vc-warn); }

@media (prefers-reduced-motion: reduce) {
  .flow, .screw, .coil-glow { animation: none; }
}
</style>
<div class="card">
<svg viewBox="0 0 400 278" role="group" data-label="scheme">
  <defs>
    <linearGradient id="fresh" gradientUnits="userSpaceOnUse" x1="12" y1="0" x2="388" y2="0">
      <stop offset="0" data-stop="outdoor"/><stop offset="0.40" data-stop="outdoor"/>
      <stop offset="0.60" data-stop="mid"/><stop offset="0.80" data-stop="mid"/>
      <stop offset="0.90" data-stop="supply"/><stop offset="1" data-stop="supply"/>
    </linearGradient>
    <linearGradient id="stale" gradientUnits="userSpaceOnUse" x1="388" y1="0" x2="12" y2="0">
      <stop offset="0" data-stop="extract"/><stop offset="0.40" data-stop="extract"/>
      <stop offset="0.60" data-stop="exhaust"/><stop offset="1" data-stop="exhaust"/>
    </linearGradient>
    <clipPath id="core-clip"><path d="${CORE}"/></clipPath>
    <clipPath id="fan-clip"><rect x="-19" y="-12.5" width="38" height="25" rx="3"/></clipPath>
  </defs>

  <g aria-hidden="true">
    <path class="house-body" d="M106,54 L251,7 L396,54 V268 Q396,274 390,274 H112 Q106,274 106,268 Z"/>
    <path class="house-roof" d="M100,56 L251,7 L402,56"/>
  </g>
  <g class="tap" data-go="device" role="link" tabindex="0"><rect class="hit" x="176" y="27" width="150" height="20" rx="6"/>
    <text class="name" x="251" y="42" text-anchor="middle" data-text="name"></text></g>
  ${tap("ventilation", 138, 59, 124, 17,
    `<text class="state" x="200" y="72" text-anchor="middle"><tspan class="state-dot">●</tspan> <tspan data-text="status"></tspan></text>`)}
  ${tap("air_temperature", 165, 76, 70, 26, `<text class="val" x="200" y="98" text-anchor="middle" data-value="target"></text>`)}
  ${press("cooler", 152, 89.5)}${press("warmer", 248, 89.5)}
  ${tap("ventilation", 176, 226, 48, 32, `<text class="speed" x="200" y="242" text-anchor="middle" data-value="speed"></text>`)}
  ${press("slower", 165, 242)}${press("faster", 235, 242)}

  <g transform="translate(0 46)">
  <path class="duct" d="${STALE}" stroke="url(#stale)"/>
  <path class="duct" d="${FRESH}" stroke="url(#fresh)"/>
  <path class="flow" data-flow="extract" d="${STALE}"/>
  <path class="flow" data-flow="supply" d="${FRESH}"/>
  <path data-arrow="supply" d="M376,155 L391,166 L376,177 Z"/>
  <path data-arrow="exhaust" d="M24,155 L9,166 L24,177 Z"/>

  <g data-core>
    <path class="core-fill" d="${CORE}"/>
    <g class="hatch" clip-path="url(#core-clip)">${hatch}</g>
  </g>
  <path class="core-edge" d="${CORE}"/>

  ${filter(121)}${filter(270)}
  ${fan("extract_fan_rpm", 134, -1)}${fan("supply_fan_rpm", 276, 1)}
  ${tap("main_heater_output", 310, 150, 44, 32,
    `<path class="coil" d="M314,175 L319,157 L324,175 L329,157 L334,175 L339,157 L344,175 L349,157"/>
     <path class="coil-glow" d="M314,175 L319,157 L324,175 L329,157 L334,175 L339,157 L344,175 L349,157"/>`)}

  ${tap("outdoor_temperature", 8, 10, 100, 48,
    `<text class="cap" x="14" y="26" data-text="outdoor"></text><text class="val" x="14" y="52" data-value="outdoor_temperature"></text>`)}
  ${tap("extract_temperature", 280, 10, 112, 48,
    `<text class="cap" x="386" y="26" text-anchor="end" data-text="extract"></text><text class="val" x="386" y="52" text-anchor="end" data-value="extract_temperature"></text>`)}
  ${tap("exhaust_temperature", 8, 180, 104, 44,
    `<text class="val" x="14" y="202" data-value="exhaust_temperature"></text><text class="cap" x="14" y="219" data-text="exhaust"></text>`)}
  ${tap("supply_temperature", 288, 180, 104, 44,
    `<text class="val" x="386" y="202" text-anchor="end" data-value="supply_temperature"></text><text class="cap" x="386" y="219" text-anchor="end" data-text="supply"></text>`)}

  ${tap("extract_fan_speed", 110, 119, 52, 16, `<text class="mini" x="136" y="132" text-anchor="middle" data-value="extract_fan_speed"></text>`)}
  ${tap("extract_fan_rpm", 108, 135, 56, 14, `<text class="unit" x="136" y="145" text-anchor="middle" data-value="extract_fan_rpm"></text>`)}
  ${tap("supply_fan_speed", 250, 119, 52, 16, `<text class="mini" x="276" y="132" text-anchor="middle" data-value="supply_fan_speed"></text>`)}
  ${tap("supply_fan_rpm", 246, 135, 60, 14, `<text class="unit" x="276" y="145" text-anchor="middle" data-value="supply_fan_rpm"></text>`)}
  ${tap("main_heater_output", 306, 119, 52, 28,
    `<text class="mini" x="332" y="132" text-anchor="middle" data-value="main_heater_output"></text><text class="unit" x="332" y="145" text-anchor="middle" data-text="heater"></text>`)}
  ${tap("filter_timer_days", 247, 87, 58, 28,
    `<text class="unit" x="276" y="97" text-anchor="middle" data-text="filters"></text><text class="mini" x="276" y="111" text-anchor="middle" data-value="filters"></text>`)}

  ${tap("heat_recovery_efficiency", 170, 98, 60, 24, `<text class="core-val" x="200" y="117" text-anchor="middle" data-value="heat_recovery_efficiency"></text>`)}
  ${tap("bypass_position", 166, 122, 68, 16, `<text class="core-cap" x="200" y="133" text-anchor="middle" data-value="core_caption"></text>`).replace('<g class="tap"', '<g class="tap" data-caption')}
  </g>
</svg>
<button type="button" class="alert" data-key="alarm_message" hidden>
  <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2 1 21h22L12 2zm1 15.5h-2v-2h2v2zm0-4h-2V9h2v4.5z"/></svg>
  <span data-text="alert"></span>
</button>
<div class="facts">
  <button type="button" class="fact" data-key="timer_remaining"><span data-text="timer"></span><span data-value="timer"></span></button>
</div>
</div>`;

/** The unit's entities by translation key; a disabled one is simply absent. */
export function findEntities(hass, deviceId) {
  const found = {};
  for (const entry of Object.values(hass.entities || {})) {
    if (entry.device_id === deviceId && entry.platform === DOMAIN && entry.translation_key) {
      found[entry.translation_key] = entry.entity_id;
    }
  }
  return found;
}

/* A speed set freely, with no preset, moves by this many percent a press. */
const PERCENT_STEP = 5;

/**
 * What a press of a button asks of Home Assistant, or `null` when there is
 * no such step. A button is enabled exactly when this returns a command.
 *
 * Less air stops at the first speed: the card never switches the unit off.
 * From standby, more air switches it on at the first speed.
 */
export function command(now, act) {
  if (act === "cooler" || act === "warmer") {
    if (now.target === null) return null;
    const temperature = now.target + (act === "warmer" ? 1 : -1);
    return temperature < now.coolest || temperature > now.warmest
      ? null
      : { domain: "climate", service: "set_temperature", data: { temperature } };
  }
  if (!now.hasFan) return null;
  const more = act === "faster";
  if (!now.running) {
    return more && now.presets.length
      ? { domain: "fan", service: "turn_on", data: { preset_mode: now.presets[0] } }
      : null;
  }
  if (now.step < 0) {
    const percentage = Math.min(100, now.percentage + (more ? PERCENT_STEP : -PERCENT_STEP));
    return percentage <= 0 || percentage === now.percentage
      ? null
      : { domain: "fan", service: "set_percentage", data: { percentage } };
  }
  const next = now.step + (more ? 1 : -1);
  return next < 0 || next >= now.presets.length
    ? null
    : { domain: "fan", service: "set_preset_mode", data: { preset_mode: now.presets[next] } };
}

const language = (code) => (TEXT[code] ? code : "en");

/* Node, where the tests run, has no elements to extend. */
const Element = globalThis.HTMLElement ?? class {};

class VentsA21Card extends Element {
  /** The form of the visual editor: which unit, and what to call it. */
  static getConfigForm() {
    const text = TEXT[language(document.documentElement.lang)];
    return {
      schema: [
        { name: "device_id", required: true, selector: { device: { filter: [{ integration: DOMAIN }] } } },
        { name: "name", selector: { text: {} } },
      ],
      computeLabel: (field) => (field.name === "device_id" ? text.unit : text.title),
    };
  }

  /** A new card starts on the first unit there is. */
  static getStubConfig(hass) {
    const entry = Object.values((hass && hass.entities) || {}).find(
      (candidate) => candidate.platform === DOMAIN && candidate.device_id
    );
    return { device_id: entry ? entry.device_id : "" };
  }

  setConfig(config) {
    if (!config || !config.device_id) throw new Error("Choose a Vents A21 unit");
    this._config = config;
    this._registry = null;
    this._seen = null;
    if (this._hass) this.hass = this._hass;
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._config) return;
    if (!this.shadowRoot) {
      /* Home Assistant's own card element where there is one. */
      const shell = customElements.get("ha-card")
        ? TEMPLATE.replace('<div class="card">', '<ha-card class="card">').replace(/<\/div>\s*$/, "</ha-card>")
        : TEMPLATE;
      this.attachShadow({ mode: "open" }).innerHTML = shell;
      this.shadowRoot.addEventListener("click", (event) => this._pressed(event));
      this.shadowRoot.addEventListener("keydown", (event) => {
        if ((event.key === "Enter" || event.key === " ") && event.target.closest("g.tap, g.btn")) {
          event.preventDefault();
          this._pressed(event);
        }
      });
    }
    /* Home Assistant sets `hass` on every state change anywhere. The card is
       redrawn only when something it shows has changed. */
    if (hass.entities !== this._registry) {
      this._registry = hass.entities;
      this._ids = findEntities(hass, this._config.device_id);
    }
    const seen = [
      hass.locale && hass.locale.language,
      hass.devices,
      ...Object.values(this._ids).map((id) => hass.states[id]),
    ];
    if (this._seen && seen.length === this._seen.length && seen.every((item, at) => item === this._seen[at])) return;
    this._seen = seen;
    this._update();
  }

  /** Height in the masonry view, in units of 50 px. */
  getCardSize() {
    return 6;
  }

  /** Size in the sections view: the full width of a section, as high as the drawing. */
  getGridOptions() {
    return { columns: 12, min_columns: 9, rows: "auto" };
  }

  _pressed(event) {
    const button = event.target.closest("[data-act]");
    if (button) {
      if (button.getAttribute("aria-disabled") !== "true") this._act(button.dataset.act);
      return;
    }
    if (event.target.closest("[data-go]")) {
      /* The way Home Assistant's own cards move to another page. */
      history.pushState(null, "", `/config/devices/device/${this._config.device_id}`);
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
      return;
    }
    const target = event.target.closest("[data-key]");
    const entityId = target && this._ids[target.dataset.key];
    if (!entityId) return;
    this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId }, bubbles: true, composed: true }));
  }

  _act(act) {
    const asked = command(this._control, act);
    if (!asked) return;
    const entity = this._ids[asked.domain === "fan" ? "ventilation" : "air_temperature"];
    this._hass.callService(asked.domain, asked.service, asked.data, { entity_id: entity });
  }

  _update() {
    const hass = this._hass, root = this.shadowRoot, ids = this._ids;
    const lang = language(hass.locale && hass.locale.language);
    const text = TEXT[lang];
    const state = (key) => (ids[key] ? hass.states[ids[key]] : undefined);
    const number = (key) => {
      const value = parseFloat(state(key) && state(key).state);
      return Number.isFinite(value) ? value : null;
    };
    const isOn = (key) => Boolean(state(key)) && state(key).state === "on";
    const shown = (stateObj) => (hass.formatEntityState ? hass.formatEntityState(stateObj) : stateObj.state);
    const unit = (value, name, digits = 0, display = "short") =>
      value === null ? "—" : new Intl.NumberFormat(lang, {
        style: "unit", unit: name, unitDisplay: display,
        minimumFractionDigits: digits, maximumFractionDigits: digits,
      }).format(value);

    const outdoor = number("outdoor_temperature"), supply = number("supply_temperature");
    const extract = number("extract_temperature"), exhaust = number("exhaust_temperature");
    const supplyFan = number("supply_fan_speed") || 0, extractFan = number("extract_fan_speed") || 0;
    const heater = number("main_heater_output") || 0, bypass = number("bypass_position") || 0;
    const efficiency = number("heat_recovery_efficiency");

    /* No probe sits between the exchanger and the heater: estimate what the
       exchanger alone gave, only to colour that stretch of duct. */
    let mid = supply;
    if (heater > 0 && [outdoor, supply, extract, exhaust].every((t) => t !== null)) {
      const gained = (extract - exhaust) * (1 - bypass / 100);
      mid = Math.min(Math.max(outdoor + gained, Math.min(outdoor, supply)), Math.max(outdoor, supply));
    }
    const colors = { outdoor, supply, extract, exhaust, mid };
    for (const stop of root.querySelectorAll("[data-stop]")) {
      stop.style.stopColor = temperatureColor(colors[stop.dataset.stop]);
    }
    for (const arrow of root.querySelectorAll("[data-arrow]")) {
      arrow.style.fill = temperatureColor(colors[arrow.dataset.arrow]);
    }

    const moving = { supply: supplyFan, extract: extractFan };
    for (const flow of root.querySelectorAll("[data-flow]")) {
      const percent = moving[flow.dataset.flow];
      flow.toggleAttribute("data-still", percent <= 0);
      flow.style.setProperty("--vc-flow", `${(DOT_GAP / airSpeed(percent)).toFixed(3)}s`);
    }
    for (const rotor of root.querySelectorAll("[data-rotor]")) {
      const percent = rotor.dataset.rotor === "supply_fan_rpm" ? supplyFan : extractFan;
      rotor.toggleAttribute("data-still", percent <= 0);
      rotor.style.setProperty("--vc-screw", `${(PITCH / airSpeed(percent)).toFixed(3)}s`);
    }
    root.querySelector("[data-core]").style.opacity = String(1 - bypass / 100);
    /* Even a heater barely on is seen to breathe. */
    root.host.style.setProperty("--vc-heater", String(Math.min(1, Math.max(0.45, heater / 100))));

    const filterState = state("filter_state") && state("filter_state").state;
    const dirty = Boolean(filterState) && !["clean", "unknown", "unavailable"].includes(filterState);
    for (const drawn of root.querySelectorAll("[data-filter]")) drawn.toggleAttribute("data-dirty", dirty);

    const rpm = (key) => (number(key) === null ? "" : `${new Intl.NumberFormat(lang).format(number(key))} ${text.rpm}`);
    const timer = number("timer_remaining"), days = number("filter_timer_days");
    const climate = state("air_temperature");
    const target = climate && Number.isFinite(parseFloat(climate.attributes.temperature))
      ? parseFloat(climate.attributes.temperature) : null;
    const values = {
      outdoor_temperature: unit(outdoor, "celsius", 1), supply_temperature: unit(supply, "celsius", 1),
      extract_temperature: unit(extract, "celsius", 1), exhaust_temperature: unit(exhaust, "celsius", 1),
      supply_fan_speed: unit(number("supply_fan_speed"), "percent"),
      extract_fan_speed: unit(number("extract_fan_speed"), "percent"),
      supply_fan_rpm: rpm("supply_fan_rpm"), extract_fan_rpm: rpm("extract_fan_rpm"),
      main_heater_output: unit(number("main_heater_output"), "percent"),
      heat_recovery_efficiency: unit(efficiency, "percent"),
      core_caption: bypass > 0 ? `${text.bypass} ${unit(bypass, "percent")}` : text.recovery,
      target: unit(target, "celsius"),
      filters: unit(days, "day", 0, "long"),
      timer: unit(timer, "minute"),
    };
    for (const node of root.querySelectorAll("[data-value]")) {
      if (node.dataset.value in values) node.textContent = values[node.dataset.value];
    }

    /* What the unit is doing, in a word or two, and how fast it runs. */
    const ventilation = state("ventilation");
    const running = Boolean(ventilation) && ventilation.state === "on";
    const action = climate && climate.attributes.hvac_action;
    let tone = "var(--vc-muted)", status = text.standby;
    if (running) {
      const doing = action === "heating" ? "heating" : action === "cooling" ? "cooling" : "ventilation";
      tone = { heating: "var(--vc-heat)", cooling: "var(--vc-cool)", ventilation: "var(--vc-ok)" }[doing];
      const extra = isOn("boost_active") ? text.boost : isOn("fireplace_active") ? text.fireplace : "";
      status = extra ? `${text[doing]}, ${extra}` : text[doing];
    }
    const presets = (ventilation && ventilation.attributes.preset_modes) || [];
    const step = running ? presets.indexOf(ventilation.attributes.preset_mode) : -1;
    const percentage = ventilation ? parseFloat(ventilation.attributes.percentage) || 0 : 0;
    const speed = root.querySelector('[data-value="speed"]');
    speed.textContent = !ventilation ? "—" : !running ? "0" : step < 0 ? unit(percentage, "percent") : String(step + 1);
    speed.classList.toggle("wide", speed.textContent.length > 1);

    this._control = {
      hasFan: Boolean(ventilation), running, presets, step, percentage, target,
      coolest: Number((climate && climate.attributes.min_temp) ?? 15),
      warmest: Number((climate && climate.attributes.max_temp) ?? 30),
    };
    for (const button of root.querySelectorAll("[data-act]")) {
      const act = button.dataset.act;
      button.setAttribute("aria-disabled", String(command(this._control, act) === null));
      button.setAttribute("aria-label", text[act]);
      button.style.display = ids[act === "slower" || act === "faster" ? "ventilation" : "air_temperature"] ? "" : "none";
    }

    const alarm = state("alarm_state") && state("alarm_state").state;
    const raised = alarm === "alarm" || alarm === "warning";
    if (alarm === "alarm") tone = "var(--vc-err)";
    root.host.style.setProperty("--vc-tone", tone);

    const alert = root.querySelector(".alert");
    alert.hidden = !raised || !state("alarm_message");
    alert.style.setProperty("--vc-sev", alarm === "alarm" ? "var(--vc-err)" : "var(--vc-warn)");

    const device = (hass.devices || {})[this._config.device_id] || {};
    /* The name stands under the roof's peak, so a long one is cut short. */
    const fit = (name) => (name.length > 18 ? `${name.slice(0, 17)}…` : name);
    const words = {
      ...text, status, name: fit(this._config.name || device.name_by_user || device.name || "Vents A21"),
      alert: raised && state("alarm_message") ? shown(state("alarm_message")) : "",
    };
    for (const node of root.querySelectorAll("[data-text]")) node.textContent = words[node.dataset.text];
    root.querySelector("[data-label]").setAttribute("aria-label", text.scheme);
    root.querySelector("[data-go]").setAttribute("aria-label", text.device);

    /* With the bypass shut, the caption under the efficiency opens the efficiency too. */
    root.querySelector("[data-caption]").dataset.key =
      bypass > 0 || !ids.heat_recovery_efficiency ? "bypass_position" : "heat_recovery_efficiency";

    /* What cannot be opened or has nothing to say is left out. */
    for (const node of root.querySelectorAll("[data-key]")) {
      const key = node.dataset.key, id = ids[key];
      const idle = (key === "timer_remaining" && !(timer > 0)) || (key === "main_heater_output" && heater <= 0);
      if (node.matches("button")) node.hidden = node.classList.contains("alert") ? alert.hidden : !id || idle;
      else node.style.display = id && !idle ? "" : "none";
      if (id && hass.states[id]) {
        node.setAttribute("aria-label", `${hass.states[id].attributes.friendly_name}. ${text.history}`);
      }
    }
    root.querySelector('[data-key="filter_timer_days"]').dataset.tone = dirty ? "warn" : "";
    const facts = root.querySelector(".facts");
    facts.hidden = [...facts.children].every((fact) => fact.hidden);
  }
}

if (globalThis.customElements && !customElements.get(CARD)) {
  customElements.define(CARD, VentsA21Card);
  /* What the card picker of the dashboard editor lists. */
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: CARD,
    name: "Vents A21",
    description: "The unit as an air-flow scheme, with its speed and target temperature.",
    preview: true,
    documentationURL: "https://github.com/ababak/ha-vents-a21#dashboard-card",
  });
}
