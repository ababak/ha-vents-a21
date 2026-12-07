// Tests for the dashboard card's logic: what it works out, not what it draws.
// The one test of the drawing is that the README's pictures keep up with it.
// Run with `node --test tests/card.test.mjs` (make test does).

import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const file = new URL("../custom_components/vents_a21_modbus/www/vents-a21-card.js", import.meta.url);
// Loaded from memory: Node then takes the file for the module it is, whatever its name says.
const source = await readFile(file, "utf8");
const card = await import(`data:text/javascript;base64,${Buffer.from(source).toString("base64")}`);

const PRESETS = ["speed_1", "speed_2", "speed_3"];
/** A unit running at its first speed, wanting 22 °C. */
const unit = (changes = {}) => ({
  hasFan: true, running: true, presets: PRESETS, step: 0, percentage: 40,
  target: 22, coolest: 15, warmest: 30, ...changes,
});
const fan = (service, data) => ({ domain: "fan", service, data });

test("both languages have the same texts", () => {
  assert.deepEqual(Object.keys(card.TEXT.uk).sort(), Object.keys(card.TEXT.en).sort());
});

test("colder air is drawn bluer and warmer air redder", () => {
  const red = (hex) => parseInt(hex.slice(1, 3), 16);
  const blue = (hex) => parseInt(hex.slice(5, 7), 16);
  const shades = [-10, 0, 10, 20, 30].map(card.temperatureColor);

  for (const shade of shades) assert.match(shade, /^#[0-9a-f]{6}$/);
  assert.ok(blue(shades[0]) > red(shades[0]));
  assert.ok(red(shades[4]) > blue(shades[4]));
  // Beyond either end of the scale the colour stays as it is at the end.
  assert.equal(card.temperatureColor(-40), card.temperatureColor(-15));
  assert.equal(card.temperatureColor(60), card.temperatureColor(32));
});

test("a temperature that is not known has no colour of its own", () => {
  assert.equal(card.temperatureColor(null), "var(--vc-idle)");
});

test("the air is drawn faster the faster the fan runs, and never stands while it runs", () => {
  assert.ok(card.airSpeed(0) > 0);
  assert.ok(card.airSpeed(100) > card.airSpeed(40));
});

test("the unit's entities are found by device, integration and translation key", () => {
  const hass = {
    entities: {
      "sensor.a": { entity_id: "sensor.a", device_id: "unit", platform: "vents_a21_modbus", translation_key: "outdoor_temperature" },
      "sensor.renamed": { entity_id: "sensor.renamed", device_id: "unit", platform: "vents_a21_modbus", translation_key: "supply_temperature" },
      // Another unit, another integration on the same device, and an entity with no key.
      "sensor.b": { entity_id: "sensor.b", device_id: "other", platform: "vents_a21_modbus", translation_key: "outdoor_temperature" },
      "sensor.c": { entity_id: "sensor.c", device_id: "unit", platform: "template", translation_key: "extract_temperature" },
      "sensor.d": { entity_id: "sensor.d", device_id: "unit", platform: "vents_a21_modbus" },
    },
  };

  assert.deepEqual(card.findEntities(hass, "unit"), {
    outdoor_temperature: "sensor.a",
    supply_temperature: "sensor.renamed",
  });
  assert.deepEqual(card.findEntities({}, "unit"), {});
});

test("more air steps through the speeds and stops at the last", () => {
  assert.deepEqual(card.command(unit({ step: 0 }), "faster"), fan("set_preset_mode", { preset_mode: "speed_2" }));
  assert.deepEqual(card.command(unit({ step: 1 }), "faster"), fan("set_preset_mode", { preset_mode: "speed_3" }));
  assert.equal(card.command(unit({ step: 2 }), "faster"), null);
});

test("less air stops at the first speed: the card never switches the unit off", () => {
  assert.deepEqual(card.command(unit({ step: 2 }), "slower"), fan("set_preset_mode", { preset_mode: "speed_2" }));
  assert.equal(card.command(unit({ step: 0 }), "slower"), null);
});

test("from standby, more air switches the unit on at its first speed", () => {
  const standby = unit({ running: false, step: -1 });

  assert.deepEqual(card.command(standby, "faster"), fan("turn_on", { preset_mode: "speed_1" }));
  assert.equal(card.command(standby, "slower"), null);
});

test("a speed set freely moves by five percent and is never taken to nothing", () => {
  const free = (percentage) => unit({ step: -1, percentage });

  assert.deepEqual(card.command(free(65), "faster"), fan("set_percentage", { percentage: 70 }));
  assert.deepEqual(card.command(free(65), "slower"), fan("set_percentage", { percentage: 60 }));
  assert.deepEqual(card.command(free(98), "faster"), fan("set_percentage", { percentage: 100 }));
  assert.equal(card.command(free(100), "faster"), null);
  assert.equal(card.command(free(5), "slower"), null);
});

test("the target temperature moves by a degree within what the unit takes", () => {
  const climate = (temperature) => ({ domain: "climate", service: "set_temperature", data: { temperature } });

  assert.deepEqual(card.command(unit(), "warmer"), climate(23));
  assert.deepEqual(card.command(unit(), "cooler"), climate(21));
  assert.equal(card.command(unit({ target: 30 }), "warmer"), null);
  assert.equal(card.command(unit({ target: 15 }), "cooler"), null);
  assert.equal(card.command(unit({ target: null }), "warmer"), null);
});

test("a unit with no fan entity takes no speed commands", () => {
  assert.equal(card.command(unit({ hasFan: false }), "faster"), null);
});

test("the README's pictures are what the card draws now", async () => {
  const picture = await import("../scripts/build_card.mjs");
  // Which kind of space stands before a unit depends on the Node that formats the number.
  const spaced = (text) => text.replace(/[\u00a0\u202f]/g, " ");

  for (const [lang, path] of Object.entries(picture.FILES)) {
    const kept = await readFile(new URL(`../${path}`, import.meta.url), "utf8");
    assert.equal(spaced(kept), spaced(picture.render(lang)), `${path} is out of date: run make card`);
  }
});
