# Teams

Ten fictional clubs, 15 players each. A match can field from **5 to 11**
players per team; the remaining players are available on the bench.

## JSON schema

Each `teams/<id>.json` contains:

- `id`, `name`, `short_name`, `city`, `stadium`, `tier`;
- `colors`: primary, secondary, accent, keeper;
- `kit.shirt`: three shades used to recolour the pixel-art shirt;
- `default_formation`: a formation known for 11v11;
- `players`: exactly 15 entries.

Player:

```json
{
  "id": "bones-01",
  "name": "Dax Haze",
  "number": 1,
  "positions": ["GK"],
  "attributes": {
    "reflexes": 88,
    "handling": 84,
    "diving": 86,
    "gk_positioning": 87,
    "kicking": 74
  }
}
```

Attributes use the 0–100 scale from `football_sma/attributes.py`. The overall
rating and the ATT/MID/DEF team ratings are computed by the loader.

`teams/schema.json` is a JSON Schema version of this contract.

## Validation

```bash
python -m pytest tests/test_game_core.py -q
```

The loader checks unique ids/numbers, known positions, and a goalkeeper.
