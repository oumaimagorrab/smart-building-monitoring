from math import isfinite


REQUIRED_FIELDS = ["sensor_id", "zone", "log_type"]


def validate_log(log, *, allow_legacy=False):
    """Vérifie la structure et les valeurs d'un log."""

    if not isinstance(log, dict):
        return False, "Chaque log doit être un objet JSON."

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
            if isinstance(log[field], bool):
                return False, f"Le champ '{field}' doit être numérique."
            try:
                value = float(log[field])
            except (ValueError, TypeError, OverflowError):
                return False, f"Le champ '{field}' doit être numérique."

            if not isfinite(value):
                return False, f"Le champ '{field}' doit être un nombre fini."

            if field == "co2" and value > 1_000_000:
                return False, "Le CO₂ ne peut pas dépasser 1 000 000 ppm (100 %)."

            if value < 0 and field != "temperature":
                return False, f"Le champ '{field}' ne peut pas être négatif."

    return True, None


def validate_logs(logs, *, allow_legacy=False):
    """Vérifie tous les logs d'un fichier."""

    if not isinstance(logs, list) or not logs:
        return False, "Le fichier ne contient aucun log."

    for index, log in enumerate(logs):
        is_valid, error = validate_log(log, allow_legacy=allow_legacy)

        if not is_valid:
            return False, f"Log {index + 1} : {error}"

    return True, None

