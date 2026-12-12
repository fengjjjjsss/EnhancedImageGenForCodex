"""Create missing local registries and blank profiles, preserving existing assets."""
from pathlib import Path

from asset_lib import KINDS, ROOT, inside


def initialize(root=ROOT):
    # Only a fresh library may declare itself unbound. Never replace missing
    # rig data in a project that already has registered subjects.
    rigs = inside(root, 'Shared/assets/rigs')
    if not rigs.exists() and not inside(root, 'assets/characters/registry.yaml').exists():
        rigs.mkdir(parents=True)
        with (rigs / 'hero_body_types.yaml').open('x', encoding='utf-8') as stream:
            stream.write('schema_version: 1\nmode: unbound\nbody_types: {}\nsubjects: {}\n')
    for folder in [f'assets/{name}' for name in KINDS.values()] + ['Shared/assets/structures']:
        files = {'registry.yaml': b'schema_version: 1\nassets: []\n'}
        if folder.startswith('assets/'):
            files['_template/profile.yaml'] = (ROOT / 'templates' / (Path(folder).name + '.yaml')).read_bytes()
        for name, contents in files.items():
            target = inside(root, folder + '/' + name)
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                with target.open('xb') as stream:
                    stream.write(contents)
            except FileExistsError:
                if not target.is_file():
                    raise


if __name__ == '__main__':
    initialize()
    print('Local registries initialized. Existing files preserved.')
