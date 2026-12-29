
import csv
import json
import os


def read_csv(file_path):
    """Lire un fichier CSV et retourner ses lignes."""
    with open(file_path, "r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, strict=True)
        try:
            rows = list(reader)
        except csv.Error as error:
            raise ValueError(f"CSV invalide à la ligne {reader.line_num or 1}.") from error
        if any(None in row for row in rows):
            raise ValueError("CSV invalide : une ligne contient plus de colonnes que l’en-tête.")
        return [{key: value for key, value in row.items()
                 if value is not None and value.strip()} for row in rows]


def read_json(file_path):
    """Lire un fichier JSON et retourner ses données."""
    with open(file_path, "r", encoding="utf-8") as file:
        try:
            data = json.load(file)
        except json.JSONDecodeError as error:
            raise ValueError(
                f"JSON invalide (ligne {error.lineno}, colonne {error.colno})."
            ) from error

    # Accepter un objet JSON ou une liste d'objets
    if isinstance(data, dict):
        return [data]

    if isinstance(data, list):
        return data

    raise ValueError("Le fichier JSON doit contenir un objet ou une liste d'objets.")


def read_txt(file_path):
    """Read one pipe-separated log per line, after a header."""
    fields = None
    logs = []
    with open(file_path, "r", encoding="utf-8-sig") as file:
        for line_number, line in enumerate(file, 1):
            if not line.strip():
                continue
            values = [value.strip() for value in line.split("|")]
            if fields is None:
                if len(values) < 2 or "" in values or len(set(values)) != len(values):
                    raise ValueError(f"TXT, ligne {line_number} : en-tête invalide. Utilisez le séparateur |.")
                fields = values
                continue
            if len(values) != len(fields):
                raise ValueError(
                    f"TXT, ligne {line_number} : {len(fields)} champs attendus, "
                    f"{len(values)} trouvés."
                )
            logs.append({field: value for field, value in zip(fields, values) if value})
    return logs


def read_file(file_path):
    """Détecter le format et lire le fichier."""
    extension = os.path.splitext(file_path)[1].lower()

    if extension == ".csv":
        return read_csv(file_path)

    if extension == ".json":
        return read_json(file_path)

    if extension == ".txt":
        return read_txt(file_path)

    raise ValueError("Format non accepté. Utilisez CSV, JSON ou TXT.")
