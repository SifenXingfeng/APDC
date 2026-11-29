"""Split cached map entity restoration into seven daily batches."""
import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/unit_overhaul'))
from cw import parse

REPORT = ROOT / 'docs/pollution/20261123-model-restore-batches'
DAYS = 7
CLOUD_EFFECT = 'APDC_cloud_reassert_cached'
WALL_EFFECT = 'APDC_wall_models_reassert'


def opening_cloud_states():
    path = ROOT / 'tools/assets/pollution/initial_states.json'
    return {int(sid) for sid, state in json.loads(path.read_text('utf-8')).items() if state['level'] > 0}


def opening_wall_states():
    path = ROOT / 'tools/assets/isolation_wall/topology.json'
    return {int(sid) for sid in json.loads(path.read_text('utf-8'))['opening_states']}


def distribute(blocks, opening):
    batches = [[] for _ in range(DAYS)]
    work = [0] * DAYS
    for sid, script in sorted(blocks.items(), key=lambda row: (
            row[0] not in opening, -row[1].count('create_'), row[0])):
        batch = min(range(DAYS), key=lambda i: (work[i], len(batches[i]), i))
        batches[batch].append((sid, script))
        work[batch] += 1 + script.count('create_')
    return batches


def batch_restore_effect(source, name, opening):
    start = source.index(f'{name} = {{')
    tail = source[start:]
    restore = parse(tail)[0]
    newline = '\r\n' if tail.startswith(f'{name} = {{\r\n') else '\n'
    counter = f'global.{name}_day'
    if restore.get('modulo_variable'):
        return source

    blocks = {int(node.key): tail[node.start:node.end] for node in restore.children}
    assert len(blocks) == len(restore.children)
    batches = distribute(blocks, opening)
    dispatch = [f'{name} = {{',
                f'    if = {{ limit = {{ NOT = {{ has_variable = {counter} }} }} set_variable = {{ {counter} = 0 }} }}']
    for index in range(DAYS):
        condition = 'if' if index == 0 else 'else_if'
        dispatch.append(f'    {condition} = {{ limit = {{ check_variable = {{ {counter} = {index} }} }} {name}_batch_{index} = yes }}')
    dispatch.extend([f'    add_to_variable = {{ {counter} = 1 }}',
                     f'    modulo_variable = {{ {counter} = {DAYS} }}', '}'])
    for index, batch in enumerate(batches):
        dispatch.append(f'{name}_batch_{index} = {{')
        dispatch.extend(script for _, script in sorted(batch))
        dispatch.append('}')
    return source[:start] + newline.join(dispatch) + tail[restore.end:]


def batch_summary(text, name, opening):
    effects = {node.key: node for node in parse(text[text.index(f'{name} = {{'):])}
    counter = f'global.{name}_day'
    dispatch = effects[name]
    assert dispatch.get('modulo_variable').val(counter) == str(DAYS)
    assert dispatch.get('add_to_variable').val(counter) == '1'
    seen = set()
    stats = []
    for index in range(DAYS):
        batch = f'{name}_batch_{index}'
        matching = [n for n in dispatch.children if n.get(batch)]
        assert len(matching) == 1 and matching[0].get('limit').get('check_variable').val(counter) == str(index)
        states = [int(n.key) for n in effects[batch].children]
        assert states and len(states) == len(set(states)) and not seen.intersection(states)
        seen.update(states)
        stats.append({'states': len(states), 'opening_states': len(opening.intersection(states))})
    return stats


def plan():
    pending = {}
    summary = {}
    scripts = ((CLOUD_EFFECT, 'APDC_pollution_clouds.txt', opening_cloud_states()),
               (WALL_EFFECT, 'APDC_isolation_wall_models.txt', opening_wall_states()))
    for name, file, opening in scripts:
        path = ROOT / 'common/scripted_effects' / file
        old = path.read_bytes().decode('utf-8')
        new = batch_restore_effect(old, name, opening)
        summary[name] = batch_summary(new, name, opening)
        pending[path] = new.encode('utf-8')
    for filename, effect in (('zzzz_APDC_pollution_clouds.txt', CLOUD_EFFECT),
                             ('APDC_isolation_wall.txt', 'APDC_wall_daily')):
        path = ROOT / 'common/on_actions' / filename
        source = path.read_text('utf-8')
        actions = parse(source)[0]
        assert actions.get('on_daily_GER') and not actions.get('on_daily'), path
        assert source.count(f'{effect} = yes') == 1, path
    return pending, summary


def write_changes(pending):
    changes = {path: data for path, data in pending.items() if path.read_bytes() != data}
    if not changes:
        return
    backup = ROOT.parent / '.codex_backups/APDC' / (datetime.now().strftime('%Y%m%d-%H%M%S') + '-map-model-batches')
    hashes = {}
    for path, data in changes.items():
        relative = path.relative_to(ROOT)
        copy = backup / 'original' / relative
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, copy)
        hashes[relative.as_posix()] = {'before': hashlib.sha256(copy.read_bytes()).hexdigest(),
                                      'after': hashlib.sha256(data).hexdigest()}
    for path, data in changes.items():
        relative = path.relative_to(ROOT).as_posix()
        assert hashlib.sha256(path.read_bytes()).hexdigest() == hashes[relative]['before']
        path.write_bytes(data)
    REPORT.mkdir(parents=True, exist_ok=True)
    (REPORT / 'installation.json').write_text(json.dumps({'backup': str(backup), 'files': hashes}, indent=2) + '\n', 'utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    pending, summary = plan()
    if args.apply:
        write_changes(pending)
    assert all(path.read_bytes() == expected for path, expected in pending.items())
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
