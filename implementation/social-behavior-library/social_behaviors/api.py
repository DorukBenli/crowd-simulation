"""Stable facade and portable recipe format; no I/O occurs on import."""
from copy import deepcopy
from pathlib import Path
from typing import Any, Mapping

from .evidence import fingerprint, fit_graph, read_json, require, validate_model, write_new
from .library import ROOT, catalog_query, keys, load_catalog, validate_config
from .planner import generate, validate_plan

JsonObject = dict[str, Any]


def example_config(name: str = 'campus') -> JsonObject:
    """Return an independent, editable example (campus or compact)."""
    require(name in ('campus', 'compact'), 'Unknown example; choose campus or compact')
    return read_json(ROOT / 'examples' / (name + '.json'))


def _object(value: Mapping[str, Any] | str | Path, label: str) -> JsonObject:
    result = read_json(value) if isinstance(value, (str, Path)) else deepcopy(value)
    require(isinstance(result, dict), label + ' must be a JSON object or file path')
    return result


class BehaviorLibrary:
    """Catalog and optional aggregate evidence, reusable across scene configs.

    Inputs and returned dictionaries are copied. Validation errors are ValueError;
    file operations may additionally raise OSError (including FileExistsError).
    Catalog operations remain the eight implemented membership operations.
    """

    def __init__(self, *, model=None, catalog=None):
        self._catalog = load_catalog() if catalog is None else _object(catalog, 'catalog')
        # Use the same catalog checks as file loading, including custom cards.
        from .library import validate_catalog
        validate_catalog(self._catalog)
        self._model = None if model is None else _object(model, 'model')
        if self._model is not None:
            validate_model(self._model)

    @classmethod
    def from_graph(cls, graph, *, bands=None, bin_minutes=120, before=None):
        """Summarize an existing schema-1 behavior graph, without rerunning extraction."""
        return cls(model=fit_graph(_object(graph, 'graph'), bands, bin_minutes, before))

    @property
    def catalog(self) -> JsonObject:
        return deepcopy(self._catalog)

    @property
    def model(self) -> JsonObject | None:
        return deepcopy(self._model)

    def query(self, config, *, minute=0, size=2) -> JsonObject:
        """Retrieve context eligibility; roster preconditions are checked during planning."""
        return deepcopy(
            catalog_query(self._catalog, _object(config, 'config'), self._model, minute, size))

    def generate(self, config, *, seed=0) -> JsonObject:
        """Generate and independently replay-validate a synthetic social event plan."""
        return deepcopy(generate(_object(config, 'config'), self._catalog, self._model, seed))

    def validate(self, plan, config) -> JsonObject:
        """Validate a plan against its exact config, catalog and evidence model."""
        return validate_plan(_object(plan, 'plan'), _object(config, 'config'), self._catalog, self._model)

    def asset(self, config, *, name='Social behavior asset', description=''):
        """Bind a scene recipe to this catalog/model for portable reuse."""
        return BehaviorAsset(config, library=self, name=name, description=description)


class BehaviorAsset:
    """Self-contained, parameterized scene recipe, not a skeletal animation clip.

    Save/load retains exact configuration, catalog and aggregate evidence. SHA-256
    detects accidental corruption; it is not a signature or an authenticity claim.
    """

    def __init__(self, config, *, library=None, name='Social behavior asset', description=''):
        require(isinstance(name, str) and bool(name.strip()), 'Asset name must be nonempty text')
        require(isinstance(description, str), 'Asset description must be text')
        require(library is None or isinstance(library, BehaviorLibrary), 'Expected BehaviorLibrary')
        library = library if library is not None else BehaviorLibrary()
        self._library = BehaviorLibrary(catalog=library.catalog, model=library.model)
        self._config = _object(config, 'config')
        validate_config(self._config, self._library._catalog, self._library._model)
        self._name, self._description = name, description

    @property
    def config(self) -> JsonObject:
        return deepcopy(self._config)

    @property
    def name(self) -> str:
        return self._name

    def generate(self, *, seed=0) -> JsonObject:
        return self._library.generate(self._config, seed=seed)

    def query(self, *, minute=0, size=2) -> JsonObject:
        return self._library.query(self._config, minute=minute, size=size)

    def validate(self, plan) -> JsonObject:
        return self._library.validate(plan, self._config)

    def with_config(self, config):
        """Return a validated variant; edit asset.config then pass the full config."""
        return BehaviorAsset(config, library=self._library, name=self._name, description=self._description)

    def to_dict(self) -> JsonObject:
        body = {'schema_version': 1, 'asset_type': 'social_behavior_recipe',
                'name': self._name, 'description': self._description,
                'config': self.config, 'catalog': self._library.catalog, 'model': self._library.model}
        return {**body, 'sha256': fingerprint(body)}

    @classmethod
    def from_dict(cls, value):
        value = _object(value, 'asset')
        keys(value, ('schema_version', 'asset_type', 'name', 'description', 'config', 'catalog', 'model', 'sha256'))
        require(type(value['schema_version']) is int and value['schema_version'] == 1,
                'Unsupported asset schema version')
        require(value['asset_type'] == 'social_behavior_recipe', 'Unsupported asset type')
        digest = value.pop('sha256')
        require(isinstance(digest, str) and digest == fingerprint(value), 'Asset checksum mismatch')
        return cls(value['config'], library=BehaviorLibrary(catalog=value['catalog'], model=value['model']),
                   name=value['name'], description=value['description'])

    def save(self, path: str | Path) -> None:
        """Write a new file; never overwrite an existing asset."""
        write_new(path, self.to_dict())

    @classmethod
    def load(cls, path: str | Path):
        return cls.from_dict(read_json(path))
