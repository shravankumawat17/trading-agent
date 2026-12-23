import json
from pathlib import Path

from pydantic import BaseModel
from pydantic.json_schema import models_json_schema

from research_app import contracts
from research_app.api import create_app

root = Path(__file__).resolve().parents[3]
output = root / "contracts"
output.mkdir(exist_ok=True)
models = [
    (obj, "serialization")
    for obj in vars(contracts).values()
    if isinstance(obj, type) and issubclass(obj, BaseModel) and obj.__module__ == contracts.__name__
]
_, schema = models_json_schema(models, title="G0 domain contracts")
(output / "domain.schema.json").write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf8")
(output / "openapi.json").write_text(
    json.dumps(create_app().openapi(), indent=2, sort_keys=True) + "\n", encoding="utf8"
)
