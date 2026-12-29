from datetime import datetime
from math import isfinite
import re


REQUIRED_FIELDS = ["sensor_id", "zone", "log_type"]


POWER_LOG_TYPE = "power"
SENSOR_FIELDS = {"temperature": "temperature", "humidity": "humidity", "light": "light_lux", "co2": "co2_ppm"}
ENERGY_FIELDS = {"electricity": "power_w", "water": "water_consumption_l", "heating": "heating_kwh"}
CATEGORY_FIELDS = {
    "sensor": ("sensor_id", "sensor_type", "zone"),
    "alert": ("severity", "alert_type", "source_sensor_id", "message", "zone"),
    "maintenance": ("equipment_id", "equipment_type"),
    "energy": ("meter_id", "energy_type"),
    "occupancy": ("room_id",),
}
MEASURE_BOUNDS = {
    "temperature": (-273.15, None), "humidity": (0, 100), "light_lux": (0, None),
    "co2_ppm": (0, 1_000_000), "co2": (0, 1_000_000), "power_w": (0, None),
    "water_consumption_l": (0, None), "heating_kwh": (0, None),
    "wear_percentage": (0, 100), "occupancy_count": (0, 2**31 - 1),
    "capacity": (1, 2**31 - 1), "occupancy_rate": (0, 100),
}
INTEGER_FIELDS = {"occupancy_count", "capacity"}
ENUM_FIELDS = {"sensor_type", "energy_type", "severity"}
POWER_TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,9})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)


def is_power_reading(log):
    return category_of(log) not in CATEGORY_FIELDS and (
        "meter_id" in log or "power_w" in log or category_of(log) == POWER_LOG_TYPE
    )


def category_of(log):
    value = log.get("log_type")
    return value.strip().lower() if isinstance(value, str) else ""


def numeric_error(field, raw):
    if isinstance(raw, bool):
        return f"Le champ '{field}' doit être numérique."
    try:
        value = float(raw)
    except (ValueError, TypeError, OverflowError):
        return f"Le champ '{field}' doit être numérique."

    if not isfinite(value):
        return f"Le champ '{field}' doit être un nombre fini."
    if field == "power_w" and value <= 0:
        return "Le champ 'power_w' doit être strictement positif."
    if field == "co2" and value > 1_000_000:
        return "Le CO₂ ne peut pas dépasser 1 000 000 ppm (100 %)."
    if value < 0 and field != "temperature":
        return f"Le champ '{field}' ne peut pas être négatif."
    return None


def validate_power_reading(log):
    for field in ("meter_id", "zone"):
        if not isinstance(log.get(field), str) or not log[field].strip():
            return False, f"Le champ '{field}' est obligatoire et doit être un texte."
    if "power_w" not in log:
        return False, "Le champ 'power_w' est obligatoire."

    error = numeric_error("power_w", log["power_w"])
    if error:
        return False, error

    error = timestamp_error(log.get("@timestamp"), "@timestamp")
    return not error, error


def timestamp_error(value, field):
    message = f"Le champ '{field}' doit être une date ISO 8601 avec fuseau (Z ou ±HH:MM)."
    if not isinstance(value, str) or not POWER_TIMESTAMP.fullmatch(value):
        return message
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return message
    return None


def category_measure_error(log, field, *, required=False):
    if field not in log:
        return f"Le champ '{field}' est obligatoire." if required else None
    raw = log[field]
    try:
        value = float(raw)
    except (TypeError, ValueError, OverflowError):
        return f"Le champ '{field}' doit être numérique."
    if isinstance(raw, bool) or not isfinite(value):
        return f"Le champ '{field}' doit être un nombre fini."
    if field in INTEGER_FIELDS and not value.is_integer():
        return f"Le champ '{field}' doit être entier."
    lower, upper = MEASURE_BOUNDS[field]
    if value < lower or (upper is not None and value > upper):
        limit = f"entre {lower} et {upper}" if upper is not None else f"supérieur ou égal à {lower}"
        return f"Le champ '{field}' doit être {limit}."
    return None


def text_error(log, field):
    if not isinstance(log.get(field), str) or not log[field].strip():
        return f"Le champ '{field}' est obligatoire et doit être un texte non vide."
    return None


def enum_value(log, field):
    return log[field].strip().lower()


def boolean_value(raw):
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, str):
        return {"true": True, "false": False}.get(raw.strip().lower())
    return None


def validate_category(log, category):
    required_text = CATEGORY_FIELDS[category]
    for field in (*required_text, *(field for field in ("zone", "message") if field in log)):
        if error := text_error(log, field):
            return error
    timestamp = next((field for field in ("@timestamp", "timestamp") if field in log), None)
    if timestamp and (error := timestamp_error(log[timestamp], timestamp)):
        return error

    if category == "sensor":
        expected = SENSOR_FIELDS.get(enum_value(log, "sensor_type"))
        if not expected:
            return "Le champ 'sensor_type' doit valoir temperature, humidity, light ou co2."
        for field in (*SENSOR_FIELDS.values(), "co2"):
            if error := category_measure_error(log, field, required=field == expected):
                return error
        if "co2" in log and "co2_ppm" in log and float(log["co2"]) != float(log["co2_ppm"]):
            return "Les champs 'co2' et 'co2_ppm' doivent être égaux."
    elif category == "alert":
        if enum_value(log, "severity") not in {"warning", "critical"}:
            return "Le champ 'severity' doit valoir warning ou critical."
    elif category == "maintenance":
        if error := category_measure_error(log, "wear_percentage", required=True):
            return error
        if boolean_value(log.get("predicted_failure")) is None:
            return "Le champ 'predicted_failure' est obligatoire et doit valoir true ou false."
    elif category == "energy":
        expected = ENERGY_FIELDS.get(enum_value(log, "energy_type"))
        if not expected:
            return "Le champ 'energy_type' doit valoir electricity, water ou heating."
        for field in ENERGY_FIELDS.values():
            if error := category_measure_error(log, field, required=field == expected):
                return error
    elif category == "occupancy":
        for field in ("occupancy_count", "capacity", "occupancy_rate"):
            if error := category_measure_error(log, field, required=field != "occupancy_rate"):
                return error
        count, capacity = float(log["occupancy_count"]), float(log["capacity"])
        if count > capacity:
            return "Le champ 'occupancy_count' ne peut pas dépasser 'capacity'."
        if "occupancy_rate" in log and abs(float(log["occupancy_rate"]) - 100 * count / capacity) > 0.5:
            return "Le champ 'occupancy_rate' est incohérent avec 'occupancy_count' et 'capacity'."
    # Validate other supplied mapped numeric fields too, so arbitrary extras cannot cause type conflicts.
    for field in MEASURE_BOUNDS.keys() & log.keys():
        if error := category_measure_error(log, field):
            return error
    return None


def normalize_log(log):
    category = category_of(log)
    if category in CATEGORY_FIELDS:
        log["log_type"] = category
        for field in set(CATEGORY_FIELDS[category]) | {"zone", "message"}:
            if field in log:
                log[field] = enum_value(log, field) if field in ENUM_FIELDS else log[field].strip()
        for field in MEASURE_BOUNDS.keys() & log.keys():
            value = float(log[field])
            log[field] = int(value) if field in INTEGER_FIELDS else value
        if category == "sensor" and "co2_ppm" in log:
            log["co2"] = log["co2_ppm"]
        elif category == "maintenance":
            log["predicted_failure"] = boolean_value(log["predicted_failure"])
        elif category == "occupancy":
            log.setdefault("occupancy_rate", 100 * log["occupancy_count"] / log["capacity"])
        if "@timestamp" not in log and "timestamp" in log:
            log["@timestamp"] = log["timestamp"]
    elif is_power_reading(log):
        log.update(meter_id=log["meter_id"].strip(), zone=log["zone"].strip(),
                   power_w=float(log["power_w"]), log_type=POWER_LOG_TYPE)
    elif "co2" in log:
        log["co2"] = float(log["co2"])
        log["log_type"] = "environment"


def validate_log(log, *, allow_legacy=False):
    """Vérifie la structure et les valeurs d'un log."""

    if not isinstance(log, dict):
        return False, "Chaque log doit être un objet JSON."

    category = category_of(log)
    if category in CATEGORY_FIELDS:
        error = validate_category(log, category)
        return not error, error

    if is_power_reading(log):
        return validate_power_reading(log)

    # Vérifier les champs obligatoires
    for field in REQUIRED_FIELDS:
        if log.get(field) is None or not str(log[field]).strip():
            return False, f"Le champ '{field}' est obligatoire."

    # Un relevé déclaré environment doit être complet, quel que soit le fichier.
    required_measures = ["temperature", "humidity", "co2"]
    if allow_legacy and str(log["log_type"]).strip().lower() != "environment" and "co2" not in log:
        required_measures.remove("co2")
    missing = [field for field in required_measures if field not in log]
    if missing:
        return False, "Mesures obligatoires manquantes : " + ", ".join(missing) + "."

    # Vérifier les mesures numériques
    numeric_fields = ["temperature", "humidity", "luminosity", "co2", "energy"]

    for field in numeric_fields:
        if field in log:
            error = numeric_error(field, log[field])
            if error:
                return False, error

    return True, None


def validate_logs(logs, *, allow_legacy=False):
    """Vérifie tous les logs d'un fichier."""

    if not isinstance(logs, list) or not logs:
        return False, "Le fichier ne contient aucun log."

    for index, log in enumerate(logs):
        is_valid, error = validate_log(log, allow_legacy=allow_legacy)

        if not is_valid:
            category = category_of(log) or "non précisée" if isinstance(log, dict) else "non précisée"
            return False, f"Log {index + 1} ({category}) : {error}"

    return True, None

