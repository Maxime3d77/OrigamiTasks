"""Native, local and deterministic JSON/CSV workflow adapter.

No dynamic Python evaluation, no network requests and no filesystem access.
Outputs are sized for the workflow log and step template engine.
"""
import csv
import io
import json
import re

from . import config

MAX_INPUT_BYTES = 100_000
MAX_ROWS = 1000
MAX_COLUMNS = 100
MAX_OUTPUT_BYTES = min(100_000, config.MAX_LOG_BYTES)
ACTIONS = frozenset({"json_select", "json_pretty", "csv_to_json", "json_to_csv"})
DELIMITERS = {"comma": ",", "semicolon": ";", "tab": "\t"}
PATH_PART = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*|0|[1-9][0-9]*")


class DataTaskError(ValueError):
    pass


def validate_config(config):
    if not isinstance(config, dict):
        raise DataTaskError("Configuration Data invalide")
    if config.get("action") not in ACTIONS:
        raise DataTaskError("Action Data inconnue")
    if not isinstance(config.get("input"), str):
        raise DataTaskError("Entrée JSON/CSV manquante")
    if config.get("delimiter", "comma") not in DELIMITERS:
        raise DataTaskError("Séparateur CSV invalide")
    path = config.get("path", "")
    if not isinstance(path, str) or len(path) > 200:
        raise DataTaskError("Chemin JSON invalide")
    if config["action"] == "json_select":
        if not path or any(not PATH_PART.fullmatch(x) for x in path.split(".")):
            raise DataTaskError("Chemin JSON simple attendu (ex. items.0.name)")
    return config


def _text(value):
    if isinstance(value, str):
        raw = value
    else:
        raise DataTaskError("L'entrée doit être un texte JSON ou CSV")
    if len(raw.encode("utf-8")) > MAX_INPUT_BYTES:
        raise DataTaskError("Entrée Data limitée à 100 Ko")
    return raw


def _json(raw):
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        raise DataTaskError("Document JSON invalide") from None


def _select(value, path):
    for part in path.split("."):
        if isinstance(value, dict):
            if part not in value:
                raise DataTaskError("Clé JSON introuvable : " + part)
            value = value[part]
        elif isinstance(value, list) and part.isdigit():
            index = int(part)
            if index >= len(value):
                raise DataTaskError("Index du tableau JSON hors limites")
            value = value[index]
        else:
            raise DataTaskError("Chemin JSON incompatible avec la valeur")
    return value


def _csv_to_json(source, delimiter):
    try:
        reader = csv.DictReader(io.StringIO(source, newline=""), delimiter=delimiter, strict=True)
        headers = reader.fieldnames or []
        if not headers or len(headers) > MAX_COLUMNS or len(set(headers)) != len(headers):
            raise DataTaskError("Entêtes CSV vides, dupliqués ou trop nombreux")
        if any(not isinstance(x, str) or not x.strip() for x in headers):
            raise DataTaskError("Entêtes CSV invalides")
        rows = []
        for record in reader:
            if len(rows) >= MAX_ROWS:
                raise DataTaskError("CSV limité à 1000 lignes")
            if None in record or any(value is None for value in record.values()):
                raise DataTaskError("Ligne CSV de largeur incohérente")
            rows.append(record)
        return rows
    except (csv.Error, UnicodeError) as exc:
        raise DataTaskError("CSV invalide : " + type(exc).__name__) from None


def _json_to_csv(value, delimiter):
    if not isinstance(value, list) or not value:
        raise DataTaskError("JSON → CSV requiert un tableau non vide d'objets")
    if len(value) > MAX_ROWS or any(not isinstance(row, dict) for row in value):
        raise DataTaskError("Tableau JSON incompatible ou trop long")
    headers = list(dict.fromkeys(key for row in value for key in row))
    if (not headers or len(headers) > MAX_COLUMNS
            or any(not isinstance(key, str) or not key for key in headers)):
        raise DataTaskError("Colonnes JSON invalides ou trop nombreuses")
    if any(any(isinstance(cell, (list, dict)) for cell in row.values()) for row in value):
        raise DataTaskError("CSV ne prend pas en charge les valeurs JSON imbriquées")
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=headers, delimiter=delimiter, lineterminator="\n")
    writer.writeheader()
    for row in value:
        writer.writerow({key: "" if row.get(key) is None else str(row.get(key)) for key in headers})
    return out.getvalue()


def execute(config):
    validate_config(config)
    source = _text(config["input"])
    action = config["action"]
    delimiter = DELIMITERS[config.get("delimiter", "comma")]
    if action == "json_select":
        result = json.dumps(_select(_json(source), config["path"]), ensure_ascii=False)
    elif action == "json_pretty":
        result = json.dumps(_json(source), ensure_ascii=False, indent=2)
    elif action == "csv_to_json":
        result = json.dumps(_csv_to_json(source, delimiter), ensure_ascii=False)
    else:
        result = _json_to_csv(_json(source), delimiter)
    if len(result.encode("utf-8")) > MAX_OUTPUT_BYTES:
        raise DataTaskError("Résultat Data limité à 100 Ko")
    return result
