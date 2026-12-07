/**
 * Build the README's picture of the dashboard card: assets/card.svg and
 * assets/card.uk.svg, the card in the light and the dark theme side by side.
 *
 * GitHub shows an SVG as an image: styles and animations inside it work,
 * scripts do not. So the drawing and its styles are taken from the card
 * itself, and this script writes in what the card's code would set at run
 * time: the readings of one moment. The picture then moves as the card does,
 * and tests/card.test.mjs fails when the card changes and the picture is
 * not built anew.
 *
 * Usage: make card   (needs Node)
 */

import { readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

const ROOT = new URL("../", import.meta.url);
const source = await readFile(new URL("custom_components/vents_a21_modbus/www/vents-a21-card.js", ROOT), "utf8");
// Loaded from memory, as the tests do: Node then takes the file for the module it is.
const card = await import(`data:text/javascript;base64,${Buffer.from(source).toString("base64")}`);

/** The pictures, by language. */
export const FILES = { en: "assets/card.svg", uk: "assets/card.uk.svg" };

/* The moment shown: a winter evening, first speed, the heater helping. */
const NOW = {
  outdoor: 0.9, supply: 22.1, extract: 16.1, exhaust: 2.4,
  fan: 40, rpm: 960, heater: 58, efficiency: 90, target: 22, filterDays: 87,
};
/* What the card would know of the unit's controls at that moment. */
const CONTROL = {
  hasFan: true, running: true, presets: ["speed_1", "speed_2", "speed_3"], step: 0, percentage: NOW.fan,
  target: NOW.target, coolest: 15, warmest: 30,
};

/* The frame stands in for Home Assistant's own card element and the page
   behind it. The dark theme is given as Home Assistant gives it, through the
   variables the card reads; the light one is the card's own defaults. */
const PAD = { top: 14, side: 16, bottom: 12 };
const MARGIN = 18;
const GAP = 20;
const FRAME = `
.page { fill: var(--page); }
.ground { fill: var(--vc-bg); stroke: var(--vc-line); }
.light { --page: #f1f3f5; }
.dark {
  --page: #101112; --card-background-color: #1c1c1c;
  --primary-text-color: #e1e1e1; --secondary-text-color: #9b9b9b;
  --divider-color: rgba(255, 255, 255, 0.12);
}`;

/** Replace every match, and fail when there is none: the card has changed under this script. */
function swap(markup, pattern, replacement) {
  let count = 0;
  const result = markup.replace(pattern, (...found) => {
    count += 1;
    return replacement(...found);
  });
  if (!count) throw new Error(`Nothing in the card matches ${pattern}; scripts/build_card.mjs needs a look`);
  return result;
}

const escape = (text) => text.replace(/&/g, "&amp;").replace(/</g, "&lt;");

/** The rules of a style sheet, one string each; a block with rules inside is one rule. */
function rules(css) {
  const found = [];
  let depth = 0, start = 0;
  for (let at = 0; at < css.length; at++) {
    if (css[at] === "{") depth += 1;
    else if (css[at] === "}" && --depth === 0) {
      found.push(css.slice(start, at + 1).trim().replace(/\s+/g, " "));
      start = at + 1;
    }
  }
  return found;
}

/** The card's styles, without what only a page with a pointer can use. */
function style() {
  const css = card.TEMPLATE.match(/<style>([\s\S]*?)<\/style>/)[1].replace(/\/\*[\s\S]*?\*\//g, "");
  const kept = rules(css + FRAME).filter((rule) => {
    const selector = rule.slice(0, rule.indexOf("{")).trim();
    const forHtml = /^(svg$|button|div\.card|\[hidden\]|\.alert|\.fact)/.test(selector);
    const forPointer = selector.split(",").every((part) => /:(hover|focus-visible|active)/.test(part));
    return !forHtml && !forPointer;
  });
  /* What the card sets on itself is set here on each of its two copies. */
  return swap(kept.join("\n"), /:host/g, () => ".card");
}

/** The scheme with the moment's readings written in: its size, its shared definitions and the drawing. */
function scheme(lang) {
  const text = card.TEXT[lang];
  const unit = (value, name, digits = 0, display = "short") =>
    new Intl.NumberFormat(lang, {
      style: "unit", unit: name, unitDisplay: display,
      minimumFractionDigits: digits, maximumFractionDigits: digits,
    }).format(value);
  const rpm = `${new Intl.NumberFormat(lang).format(NOW.rpm)} ${text.rpm}`;
  const written = {
    value: {
      outdoor_temperature: unit(NOW.outdoor, "celsius", 1), supply_temperature: unit(NOW.supply, "celsius", 1),
      extract_temperature: unit(NOW.extract, "celsius", 1), exhaust_temperature: unit(NOW.exhaust, "celsius", 1),
      supply_fan_speed: unit(NOW.fan, "percent"), extract_fan_speed: unit(NOW.fan, "percent"),
      supply_fan_rpm: rpm, extract_fan_rpm: rpm,
      main_heater_output: unit(NOW.heater, "percent"),
      heat_recovery_efficiency: unit(NOW.efficiency, "percent"),
      core_caption: text.recovery,
      target: unit(NOW.target, "celsius"),
      filters: unit(NOW.filterDays, "day", 0, "long"),
      speed: String(CONTROL.step + 1),
    },
    text: { ...text, status: text.heating, name: "Vents A21" },
  };
  /* Between the exchanger and the heater: what the exchanger alone gave, as the card estimates it. */
  const air = { ...NOW, mid: NOW.outdoor + NOW.extract - NOW.exhaust };
  const color = (place) => {
    if (!(place in air)) throw new Error(`The card colours "${place}", which the picture has no reading for`);
    return card.temperatureColor(air[place]);
  };
  const pace = (length) => `${(length / card.airSpeed(NOW.fan)).toFixed(3)}s`;

  const [whole, width, height] = card.TEMPLATE.match(/<svg viewBox="0 0 (\d+) (\d+)"[^>]*>/);
  const from = card.TEMPLATE.indexOf(whole) + whole.length;
  let body = card.TEMPLATE.slice(from, card.TEMPLATE.indexOf("</svg>", from));

  body = swap(body, /data-stop="(\w+)"/g, (_, place) => `stop-color="${color(place)}"`);
  body = swap(body, /data-arrow="(\w+)"/g, (_, place) => `fill="${color(place)}"`);
  body = swap(body, /data-flow="\w+"/g, () => `style="--vc-flow:${pace(card.DOT_GAP)}"`);
  body = swap(body, /data-rotor="\w+"/g, () => `style="--vc-screw:${pace(card.PITCH)}"`);
  body = swap(body, /data-(value|text)="(\w+)"><\//g, (_, kind, key) => {
    if (!(key in written[kind])) throw new Error(`The card shows "${key}", which the picture has nothing for`);
    return `>${escape(written[kind][key])}</`;
  });
  if (/data-(value|text)=/.test(body)) throw new Error("The card has a text this script did not fill in");
  body = swap(body, / data-act="(\w+)"/g, (_, act) =>
    card.command(CONTROL, act) === null ? ' aria-disabled="true"' : "");

  /* An image is not pressed or read out part by part: the areas to press and
     the attributes that serve the card's code go. */
  body = swap(body, /<(rect|circle) class="hit"[^>]*\/>/g, () => "");
  body = swap(body, / (role|tabindex|data-[a-z-]+)(="[^"]*")?/g, () => "");
  body = body.replace(/>\s*\n\s*</g, "><").trim();

  /* The definitions are the same for both themes and are written once. */
  const defs = body.match(/<defs>[\s\S]*?<\/defs>/)[0];
  return { width: Number(width), height: Number(height), defs, drawing: body.replace(defs, "") };
}

/** The whole picture for one language, as the text of an SVG file. */
export function render(lang) {
  const { width, height, defs, drawing } = scheme(lang);
  const cardWidth = width + 2 * PAD.side + 2, cardHeight = height + PAD.top + PAD.bottom + 2;
  const pageWidth = cardWidth + 2 * MARGIN, pageHeight = cardHeight + 2 * MARGIN;
  const total = 2 * pageWidth + GAP;
  /* Set on the card's element when it runs: how hard the heater glows, and the colour of "heating". */
  const set = `--vc-heater:${Math.min(1, Math.max(0.45, NOW.heater / 100))};--vc-tone:var(--vc-heat)`;
  const themed = (theme, x) => `<g class="card ${theme}" transform="translate(${x} 0)" style="${set}">
<rect class="page" width="${pageWidth}" height="${pageHeight}" rx="${MARGIN}"/>
<rect class="ground" x="${MARGIN + 0.5}" y="${MARGIN + 0.5}" width="${cardWidth - 1}" height="${cardHeight - 1}" rx="12"/>
<g transform="translate(${MARGIN + 1 + PAD.side} ${MARGIN + 1 + PAD.top})">${drawing}</g>
</g>`;

  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${total} ${pageHeight}" width="${total}" height="${pageHeight}">
<style>
${style()}
</style>
${defs}
${themed("light", 0)}
${themed("dark", pageWidth + GAP)}
</svg>
`;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  for (const [lang, path] of Object.entries(FILES)) {
    await writeFile(new URL(path, ROOT), render(lang));
    console.log(`wrote ${path}`);
  }
}
