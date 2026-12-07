"""Constants for the Vents A21 integration."""

DOMAIN = "vents_a21_modbus"
MANUFACTURER = "Vents"
MODEL = "A21"

DEFAULT_NAME = "Vents A21"
DEFAULT_PORT = 502
DEFAULT_UNIT_ID = 1
# The unit drops a Modbus TCP connection that stays idle for 30 seconds.
SCAN_INTERVAL = 10
# Seconds a reading of the clock drift may wobble without being a change.
CLOCK_DRIFT_TOLERANCE = 2

CONF_UNIT_ID = "unit_id"
