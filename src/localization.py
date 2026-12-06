"""Shared English/Turkish strings; English is the default."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PATH = HERE / 'Localization.json'
if not PATH.exists():
    PATH = HERE.parent / 'assets/Localization.json'
TABLE = json.loads(PATH.read_text())
LANGUAGE = 'en'

def set_language(language):
    global LANGUAGE
    LANGUAGE = language if language in ('en', 'tr') else 'en'

def translate(value):
    if not isinstance(value, str):
        return value
    pairs = TABLE if LANGUAGE == 'en' else {v: k for k, v in TABLE.items()}
    if value in pairs:
        return pairs[value]
    for key in sorted((k for k in pairs if len(k) > 15), key=len, reverse=True):
        value = value.replace(key, pairs[key])
    for key in pairs:
        if len(key) <= 15 and key.endswith(': ') and value.startswith(key):
            value = pairs[key] + value[len(key):]
            break
    return value

def output(*values, **kwargs):
    print(*(translate(value) for value in values), **kwargs)
