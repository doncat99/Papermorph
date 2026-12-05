"""Bake selected artwork into native cutPuppet parts without recolouring it.

CLI: python cast_assets.py --request request.json --recipe cast-recipe.json --book site/slug
The host independently repeats the bake from project-owned originals at acceptance.
"""
import argparse
import hashlib
import json
import math
import re
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

ID = re.compile(r'^[a-zA-Z0-9_-]{1,80}$')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def point(value, size):
    if (not isinstance(value, list) or len(value) != 2 or
            any(not isinstance(n, (int, float)) or not math.isfinite(n) for n in value) or
            not all(0 <= n <= limit for n, limit in zip(value, size))):
        raise ValueError('Cast point outside selected artwork')
    return tuple(value)


def mask(size, polygon):
    if not isinstance(polygon, list) or not 3 <= len(polygon) <= 2000:
        raise ValueError('Cast polygon needs at least three points')
    result = Image.new('L', size)
    ImageDraw.Draw(result).polygon([point(p, size) for p in polygon], fill=255)
    return result


def bake(recipe, sources, out):
    """sources maps stable cast IDs to trusted {path, concept, name}."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rigs = recipe.get('rigs', {})
    if not isinstance(rigs, dict) or not rigs or len(rigs) > 200:
        raise ValueError('缺少角色动画部件：须从选定造型切片，不能用默认纸偶替代')
    cut, bindings = {}, {}
    for rig_id, rig in rigs.items():
        if not ID.fullmatch(rig_id) or rig.get('character') not in sources:
            raise ValueError('Unknown cast identity in animation recipe')
        source = sources[rig['character']]
        with Image.open(source['path']) as im:
            art = im.convert('RGBA')
        silhouette = mask(art.size, rig['polygon'])
        for hole in rig.get('holes', []):
            silhouette = ImageChops.subtract(silhouette, mask(art.size, hole))
        silhouette = ImageChops.multiply(silhouette, art.getchannel('A'))
        parts = rig.get('parts', [])
        names = [p.get('name', '') for p in parts]
        if (len(parts) < 2 or len(parts) > 30 or 'head' not in names or
                len(set(names)) != len(names) or 'body' in names or
                any(not ID.fullmatch(n) for n in names)):
            raise ValueError('角色必须拆出 head 和至少一个工作肢体；不能只用整张立绘平移')
        anchor = point(rig['anchor'], art.size)
        body = silhouette.copy()
        layers = []
        for part in parts:
            alpha = ImageChops.multiply(silhouette, mask(art.size, part['polygon']))
            # Overlap at joints is intentional: a lifted arm must not leave a hole.
            if not part.get('overlap', False):
                body = ImageChops.subtract(body, alpha)
            layers.append((part['name'], alpha, point(part['pivot'], art.size)))
        layers.insert(0, ('body', body, anchor))
        order = rig.get('order', ['body'] + names)
        if sorted(order) != sorted(['body'] + names):
            raise ValueError('Cast layer order must include each part exactly once')
        records = {}
        for name, alpha, pivot in layers:
            box = alpha.getbbox()
            if not box or sum(alpha.histogram()[1:]) < 16:
                raise ValueError(f'Empty cast part: {rig_id}/{name}')
            piece = art.copy()
            piece.putalpha(alpha)
            filename = f'{rig_id}-{name}.png'
            piece.crop(box).save(out / filename)
            x, y, right, bottom = box
            records[name] = dict(n=name, f=filename, x=x, y=y, w=right-x, h=bottom-y, px=pivot[0], py=pivot[1])
        cut[rig_id] = dict(w=art.width, h=art.height, ax=anchor[0], ay=anchor[1], pa=list(anchor), sc=1,
                           parts=[records[n] for n in order])
        bindings[rig_id] = dict(character=rig['character'], name=source['name'], concept=source['concept'],
                                sourceSha256=digest(source['path']), files=[records[n]['f'] for n in order])
    (out / 'cut.js').write_text('window.CUT = ' + json.dumps(cut, ensure_ascii=False) + ';\n', encoding='utf-8')
    (out / 'bindings.json').write_text(json.dumps(bindings, ensure_ascii=False, indent=2), encoding='utf-8')
    return bindings


def validate(book, package, project):
    """Reconstruct from originals, never trust agent-supplied source hashes."""
    from character_concepts import concept_path
    sources = {}
    for index, c in enumerate(package.get('characters', []), 1):
        if c.get('selectedConcept'):
            if c['selectedConcept'] not in c.get('conceptCandidates', []):
                raise ValueError('Selected cast identity is stale')
            sources[f'cast-{index:02d}'] = dict(path=concept_path(project, c['selectedConcept']), concept=c['selectedConcept'], name=c['name'])
    if not sources:
        return {}
    folder = Path(book) / 'img/cut'
    if not (folder / 'recipe.json').is_file():
        raise ValueError('成片未使用已选角色造型：缺少角色切片记录，默认纸偶不能通过验收')
    recipe = json.loads((folder / 'recipe.json').read_text())
    with tempfile.TemporaryDirectory() as temp:
        bindings = bake(recipe, sources, temp)
        for expected in Path(temp).iterdir():
            actual = folder / expected.name
            same = actual.is_file()
            if same and expected.suffix == '.png':
                try:
                    with Image.open(actual) as a, Image.open(expected) as b:
                        same = a.size == b.size and a.convert('RGBA').tobytes() == b.convert('RGBA').tobytes()
                except OSError:
                    same = False
            elif same:
                same = digest(actual) == digest(expected)
            if not same:
                raise ValueError('角色部件与当前选定图片不一致: ' + expected.name)
    return bindings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--request', type=Path, required=True)
    parser.add_argument('--recipe', type=Path, required=True)
    parser.add_argument('--book', type=Path, required=True)
    args = parser.parse_args()
    request = json.loads(args.request.read_text())
    sources = {c['castAssetId']: dict(path=args.request.parent / c['imageReference'], concept=c['selectedConcept'], name=c['name'])
               for c in request['visualPackage']['characters'] if c.get('imageReference')}
    recipe = json.loads(args.recipe.read_text())
    out = args.book / 'img/cut'
    bindings = bake(recipe, sources, out)
    (out / 'recipe.json').write_text(json.dumps(recipe, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(bindings, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
