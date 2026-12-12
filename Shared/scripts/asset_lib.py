"""Shared deterministic asset helpers. Paths in YAML are relative to project root."""
from pathlib import Path
import hashlib
import copy
import math
import re
import yaml
from PIL import Image

KINDS = {"character": "characters", "style": "styles", "pose": "poses"}
FIELDS = {
    "character": "appearance face hair iris_color proportions clothing accessories palette immutable_traits mutable_traits default_style".split(),
    "style": "description linework coloring lighting palette proportions detail_density background avoid use_cases output".split(),
    "pose": "action body_direction head_direction left_hand right_hand left_leg right_leg center_of_gravity torso camera framing strict_features".split(),
}
ROOT = Path(__file__).resolve().parents[2]
STYLE_ANALYSIS_FIELDS = ('linework', 'shading', 'palette', 'proportions', 'texture', 'edges', 'detail_distribution', 'composition', 'lighting', 'negative_features')

def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", value):
        raise ValueError("ID must match [a-z][a-z0-9_-]{0,63}")
    if value in {"con", "prn", "aux", "nul", *[f"com{i}" for i in range(10)], *[f"lpt{i}" for i in range(10)]}:
        raise ValueError("ID is a reserved Windows filename")
    return value

def inside(root, value):
    if not isinstance(value, str) or not value:
        raise ValueError("path must be a non-empty project-relative string")
    relative = Path(value)
    if relative.is_absolute() or relative.drive:
        raise ValueError(f"absolute path is not allowed: {value}")
    result = (root / relative).resolve()
    if not result.is_relative_to(root.resolve()):
        raise ValueError(f"path escapes project: {value}")
    return result

def load_yaml(path):
    try:
        result = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    except (OSError, yaml.YAMLError) as exc:
        raise ValueError(f"Cannot read YAML {path}: {exc}") from exc
    if not isinstance(result, dict):
        raise ValueError(f"YAML must be a mapping: {path}")
    return result

def write_yaml(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        yaml.safe_dump(value, stream, allow_unicode=True, sort_keys=False)

def registry(root, kind):
    path = root / "assets" / KINDS[kind] / "registry.yaml"
    data = load_yaml(path)
    if data.get("schema_version") != 1 or not isinstance(data.get("assets"), list):
        raise ValueError(f"Invalid registry schema: {path}")
    return path, data

def image_valid(path):
    try:
        with Image.open(path) as image:
            image.verify()
    except (OSError, ValueError, SyntaxError) as exc:
        raise ValueError(f"Invalid or missing image {path}: {exc}") from exc

def profile_errors(root, kind, data):
    errors = []
    try:
        identifier(data.get("id"))
        if data.get("kind") != kind or data.get("schema_version") != 1:
            raise ValueError("kind/schema_version mismatch")
        for key in ["name", "version"]:
            if not isinstance(data.get(key), str) or not data[key].strip():
                raise ValueError(f"{key} must be a non-empty string")
        for key in FIELDS[kind]:
            if key not in data:
                errors.append(f"missing field: {key}")
        list_fields = {
            "character": ["clothing", "accessories", "palette", "immutable_traits", "mutable_traits"],
            "style": ["palette", "avoid", "use_cases"],
            "pose": ["strict_features"],
        }[kind]
        mapping_fields = {"character": ["hair"], "style": ["output"], "pose": []}[kind]
        for key in list_fields:
            if key in data and not isinstance(data[key], list):
                errors.append(f"{key} must be a list")
        for key in mapping_fields:
            if key in data and not isinstance(data[key], dict):
                errors.append(f"{key} must be a mapping")
        string_fields = set(FIELDS[kind]) - set(list_fields) - set(mapping_fields) - {"default_style"}
        for key in string_fields:
            if key in data and not isinstance(data[key], str):
                errors.append(f"{key} must be a string")
        if kind == "character" and data.get("default_style") is not None:
            identifier(data["default_style"])
        refs = data.get("references")
        if not isinstance(refs, list):
            raise ValueError("references must be a list")
        for index, ref in enumerate(refs):
            try:
                if not isinstance(ref, dict):
                    raise ValueError("reference must be a mapping")
                if not isinstance(ref.get("purpose"), str) or not ref["purpose"].strip():
                    raise ValueError("reference purpose must be non-empty")
                if type(ref.get("priority")) is not int or ref["priority"] < 0:
                    raise ValueError("reference priority must be a non-negative integer")
                if ref.get("approved") is not True:
                    raise ValueError("formal references require user approved: true")
                image_valid(inside(root, ref.get("path")))
            except ValueError as exc:
                errors.append(f"reference[{index}]: {exc}")
    except ValueError as exc:
        errors.append(str(exc))
    errors.extend(library_errors(root, kind, data))
    if kind == 'character' and 'anatomy' in data:
        anatomy = data['anatomy']
        if not isinstance(anatomy, dict):
            errors.append('anatomy must be a mapping')
        else:
            for field in ['locomotor_legs', 'wings']:
                if field in anatomy and (type(anatomy[field]) is not int or anatomy[field] < 0):
                    errors.append('anatomy.' + field + ' must be a non-negative integer')
            if 'human_pose_compatible' in anatomy and type(anatomy['human_pose_compatible']) is not bool:
                errors.append('human_pose_compatible must be boolean')
    if kind == 'character' and 'reference_sets' in data:
        sets = data['reference_sets']
        if not isinstance(sets, dict):
            errors.append('reference_sets must be a mapping')
        else:
            for set_id, item in sets.items():
                try:
                    identifier(set_id)
                    if not isinstance(item, dict) or any(not isinstance(item.get(k), str) or not item[k].strip() for k in ['name', 'description']):
                        raise ValueError('reference set requires name/description')
                    if not isinstance(item.get('references'), list):
                        raise ValueError('reference set requires references list')
                    overrides = item.get('visual_overrides', {})
                    if not isinstance(overrides, dict) or set(overrides) - {'clothing', 'accessories', 'form_description'}:
                        raise ValueError('visual_overrides may only set clothing/accessories/form_description')
                    for key, value in overrides.items():
                        if key == 'form_description':
                            if not isinstance(value, str) or not value.strip():
                                raise ValueError('form_description must be non-empty text')
                        elif not isinstance(value, list) or any(not isinstance(v, str) or not v.strip() for v in value):
                            raise ValueError(key + ' must be a string list')
                    selected = {k: v for k, v in data.items() if k != 'reference_sets'}
                    selected['references'] = item['references']
                    if not item['references'] and selected.get('status') == 'ready':
                        selected['status'] = 'pending'
                    for error in profile_errors(root, 'character', selected):
                        errors.append(f'reference_sets.{set_id}: {error}')
                except ValueError as exc:
                    errors.append(f'reference_sets.{set_id}: {exc}')
    if kind == 'style' and 'analysis_version' in data:
        if data['analysis_version'] != 2:
            errors.append('Unsupported style analysis_version')
        for key in STYLE_ANALYSIS_FIELDS:
            value = data.get(key)
            if key in {'palette', 'negative_features'}:
                if not isinstance(value, list) or not value or any(not isinstance(v, str) or not v.strip() for v in value):
                    errors.append(key + ' must be a non-empty string list')
            elif not isinstance(value, str) or not value.strip():
                errors.append(key + ' must be a non-empty string')
        try:
            if data.get('source_record'):
                source = load_yaml(inside(root, data['source_record']))
                if source.get('style_id') != data.get('id') or not isinstance(source.get('sources'), list):
                    raise ValueError('style source_record ID/sources mismatch')
            candidates = data.get('candidates', [])
            if not isinstance(candidates, list):
                raise ValueError('style candidates must be a list')
            for ref in candidates:
                if not isinstance(ref, dict) or not isinstance(ref.get('purpose'), str) or not ref['purpose'].strip() or ref.get('approved') is not False:
                    raise ValueError('style candidate requires purpose and approved: false')
                path = inside(root, ref.get('path'))
                image_valid(path)
                provenance = ref.get('provenance')
                if not isinstance(provenance, dict) or provenance.get('license_status') not in {'verified', 'project_created'}:
                    raise ValueError('local style candidate requires verified/project-created source; unknown sources stay metadata-only')
                if ref.get('sha256') and hashlib.sha256(path.read_bytes()).hexdigest() != ref['sha256']:
                    raise ValueError('style candidate SHA256 mismatch')
        except ValueError as exc:
            errors.append(str(exc))
    return errors


def library_errors(root, kind, data):
    """Optional library metadata; legacy character profiles remain compatible."""
    errors = []
    if 'status' not in data and 'views' not in data:
        return errors
    refs = data.get('references', [])
    if data.get('status') not in {'pending', 'ready'}:
        errors.append('status must be pending or ready')
    if data.get('status') == 'ready' and not refs:
        errors.append('ready asset requires approved references')
    requirements = data.get('reference_requirements')
    if kind == 'style' and isinstance(requirements, dict):
        minimum = requirements.get('minimum_images', 1)
        if type(minimum) is not int or minimum < 1:
            errors.append('minimum_images must be a positive integer')
        elif data.get('status') == 'ready' and isinstance(refs, list) and len(refs) < minimum:
            errors.append('ready style requires minimum_images approved references')
    if isinstance(refs, list):
        for ref in refs:
            if not isinstance(ref, dict):
                continue
            provenance = ref.get('provenance')
            if not isinstance(provenance, dict) or any(not provenance.get(key) for key in ['source_url', 'author', 'license', 'license_url', 'checked_at']):
                errors.append('library reference requires provenance: source_url/author/license/license_url/checked_at')
            elif provenance.get('license_status') != 'verified':
                errors.append('library reference license must be verified')
    if kind != 'pose' or 'views' not in data:
        return errors
    views = data['views']
    if not isinstance(views, list) or not views:
        return errors + ['views must be a non-empty list']
    seen = set()
    known_paths = {ref.get('path') for ref in refs if isinstance(ref, dict) and isinstance(ref.get('path'), str)} if isinstance(refs, list) else set()
    for view in views:
        if not isinstance(view, dict):
            errors.append('view must be a mapping')
            continue
        view_id = view.get('view_id')
        if not isinstance(view_id, str) or not view_id or view_id in seen:
            errors.append('view_id must be a unique non-empty string')
        else:
            seen.add(view_id)
        for key in ['azimuth_degrees', 'elevation_degrees', 'roll_degrees']:
            value = view.get(key)
            if type(value) not in (int, float) or not math.isfinite(value) or not -360 <= value <= 360:
                errors.append(f'{view_id}: invalid {key}')
        view_refs = view.get('references')
        if not isinstance(view_refs, list) or any(not isinstance(path, str) or path not in known_paths for path in view_refs):
            errors.append(f'{view_id}: references must be paths from approved top-level references')
        if view.get('status') not in {'pending', 'ready'}:
            errors.append(f'{view_id}: status must be pending or ready')
        if view.get('status') == 'ready' and not view_refs:
            errors.append(f'{view_id}: ready view requires approved references')
        if data.get('status') == 'ready' and view.get('status') != 'ready':
            errors.append(f'{view_id}: ready asset cannot contain pending view')
    if data.get('default_view_id') not in seen:
        errors.append('default_view_id must name an existing view')
    return errors

def resolve_asset(root, spec):
    try:
        kind, asset_id = spec.split(":", 1)
        identifier(asset_id)
        _, data = registry(root, kind)
    except (ValueError, KeyError) as exc:
        raise ValueError(f"Invalid asset selector {spec}; expected character:id, style:id or pose:id") from exc
    entries = [entry for entry in data["assets"] if isinstance(entry, dict) and entry.get("id") == asset_id]
    if len(entries) != 1:
        raise ValueError(f"Expected exactly one registered asset: {spec}")
    profile = load_yaml(inside(root, entries[0].get("path")))
    errors = profile_errors(root, kind, profile)
    if profile.get("id") != asset_id:
        errors.append("registry ID differs from profile ID")
    if errors:
        raise ValueError(f"Invalid {spec}: " + "; ".join(errors))
    return profile


def resolve_subject(root, subject_id, reference_set=None):
    """Read a subject with one explicitly selected appearance set; never mutates canon."""
    profile = copy.deepcopy(resolve_asset(root, 'character:' + subject_id))
    if reference_set is None:
        return profile
    identifier(reference_set)
    selected = profile.get('reference_sets', {}).get(reference_set)
    if not selected or not selected['references']:
        raise ValueError('Unknown or unavailable subject reference set: ' + reference_set)
    profile['references'] = copy.deepcopy(selected['references'])
    profile.update(copy.deepcopy(selected.get('visual_overrides', {})))
    profile['selected_reference_set'] = reference_set
    profile['variant_description'] = selected['description']
    return profile
