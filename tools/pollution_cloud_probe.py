"""Private feasibility probe only; never installs a production pollution cloud."""
from pathlib import Path
import argparse, hashlib, json, re, shutil, subprocess, sys, time

ROOT = Path(__file__).resolve().parents[1]
GAME = Path('D:/SteamLibrary/steamapps/common/Hearts of Iron IV')
REPORT = ROOT / 'docs/pollution/20261122-cloud-feasibility'
sys.path.insert(0, str(ROOT / 'tools'))
from pollution import parse, patches, write_json


def prepare(profile):
    from sea_pollution import private_profile
    private_profile(profile)
    settings = profile / 'settings.txt'
    settings.write_text(settings.read_text('utf8').replace('x=1280 y=720', 'x=1920 y=1080'), 'utf8')
    driver = profile / 'driver'
    (driver / 'gfx/particles/environment').mkdir(parents=True)
    (driver / 'gfx/entities').mkdir(parents=True)
    text = (GAME / 'gfx/particles/environment/lightning_storm_clouds.asset').read_text('utf-8-sig')
    node = parse(text)[0]
    for level in (25, 100):
        edits = []
        name = node.get('name')
        edits.append((name.value_start, name.value_end, '"QA_cloud_' + str(level) + '_file"'))
        for sub in node.children:
            if sub.key != 'subsystem':
                continue
            color = sub.get('color')
            cloud = sub.val('name') == 'cloud'
            for key, value in zip(('x', 'y', 'z'), (32, 95, 59) if cloud else (210, 255, 222)):
                n = color.get(key)
                edits.append((n.value_start, n.value_end, str(value)))
            n = color.get('alpha')
            base = 225 if cloud else 140
            edits.append((n.value_start, n.value_end, '{ ' + str(base * level / 100) + ',' + ('cloud_fade 10' if cloud else 'smoke_fade 20') + ' }'))
            if cloud:
                for key, value in (('max_amount', '8'), ('emission', '3'), ('velocity', '{ 0.4 0.2 }')):
                    n = sub.get(key)
                    edits.append((n.value_start, n.value_end, value))
            else:
                for key, value in (('max_amount', '2'), ('emission', '0.5')):
                    n = sub.get(key)
                    edits.append((n.value_start, n.value_end, value))
        (driver / f'gfx/particles/environment/QA_cloud_{level}.asset').write_text(patches(text, edits), 'utf8')
    (driver / 'gfx/entities/QA_cloud.gfx').write_text('objectTypes = {\n' + ''.join(
        f'pdxparticle = {{ name = "QA_cloud_{level}_particle" type = "QA_cloud_{level}_file" scale = 1 }}\n' for level in (25, 100)) + '}\n', 'utf8')
    (driver / 'gfx/entities/QA_cloud.asset').write_text(''.join(
        f'entity = {{ name = "QA_cloud_{level}_entity" cull_radius = 150 default_state = "idle" state = {{ name = "idle" state_time = 2 looping = no event = {{ time = 0 particle = "QA_cloud_{level}_particle" keep_particle = yes }} }} }}\n'
        for level in (25, 100)), 'utf8')
    setup = ' '.join(f'create_entity = {{ entity = "QA_cloud_{level}_entity" id = {identity} state = 64 x = {x} y = 0 z = 0 scale = 1 min_zoom = 2000 }}'
                     for level, identity, x in ((100, 970001, -65), (25, 970002, 65)))
    (driver / 'events/QA_cloud.txt').write_text('add_namespace = QA_cloud\ncountry_event = { id = QA_cloud.1 hidden = yes is_triggered_only = yes immediate = { ' + setup + ' log = "QA_CLOUD READY left=100 right=25" } }\n', 'utf8')
    (driver / 'common/on_actions/zzzzzz_QA_cloud.txt').write_text('on_actions = { on_daily_GER = { effect = { if = { limit = { NOT = { has_country_flag = QA_cloud_started } } set_country_flag = QA_cloud_started country_event = { id = QA_cloud.1 hours = 1 } } } } }\n', 'utf8')
    protected = [p for folder in ('common', 'events', 'interface') for p in (ROOT / folder).rglob('*pollution*') if p.is_file()]
    protected += list((ROOT / 'gfx/entities').glob('*.asset')) + list((ROOT / 'gfx/entities').glob('*.gfx'))
    protected += [ROOT / 'gfx/FX' / name for name in ('pdxmap.shader', 'pdxwater.shader', 'gf_map_style.fxh')]
    write_json(profile / 'production-protection.json', {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in protected})
    write_json(profile / 'fixture.json', {'purpose': 'opacity presets / drift / flashes / removal only', 'production_installed': False, 'levels': [25, 100], 'state': 64, 'ids': [970001, 970002], 'source': 'vanilla lightning_storm_clouds.asset', 'opacity_is_static_per_preset': True, 'visual_feasibility': 'candidate fixture; not verified by generation or clean logs'})
    print(profile)


def console(profile, command):
    if len(command) > 240 or '\n' in command or '\r' in command:
        raise ValueError('Private console commands must fit one input line of at most 240 characters')
    sys.path.insert(0, str(ROOT / 'tools/parliament'))
    from private_messages import PrivateWindow
    w = PrivateWindow(profile)
    try:
        w.send(0x7, 0, 0)
        w.send(0x100, 0xC0, 0x290001)
        w.send(0x101, 0xC0, 0xc0290001)
        time.sleep(.2)
        for c in command:
            w.send(0x102, ord(c), 0)
        w.send(0x100, 13, 0x1c0001)
        w.send(0x101, 13, 0xc01c0001)
        time.sleep(.5)
        w.send(0x100, 0xC0, 0x290001)
        w.send(0x101, 0xC0, 0xc0290001)
    finally:
        w.close()
    path = profile / 'probe-actions.json'
    rows = json.loads(path.read_text('utf8')) if path.exists() else []
    rows.append({'console': command, 'input_desktop_switched': False, 'system_keyboard_injected': False})
    write_json(path, rows)


def capture(profile, label):
    subprocess.run([sys.executable, '-X', 'utf8', str(ROOT / 'tools/cold_war/capture_private.py'), str(profile)], check=True)
    REPORT.mkdir(parents=True, exist_ok=True)
    shutil.copy2(profile / 'private-window.png', REPORT / (label + '.png'))


def verify(profile):
    before = json.loads((profile / 'production-protection.json').read_text('utf8'))
    changed = [p for p, h in before.items() if hashlib.sha256(Path(p).read_bytes()).hexdigest() != h]
    user = json.loads((profile / 'user-file-protection.json').read_text('utf8'))['user_files_before']
    user_changed = [p for p, h in user.items() if hashlib.sha256(Path(p).read_bytes()).hexdigest() != h]
    error = (profile / 'logs/error.log').read_text('utf-8-sig', errors='replace')
    issues = [x for x in error.splitlines() if 'QA_cloud' in x or 'QA_CLOUD' in x]
    stop = json.loads((profile / 'silent-stop.json').read_text('utf-8-sig'))
    result = {'production_files_checked': len(before), 'production_files_changed': changed, 'user_files_changed': user_changed, 'particle_errors': issues, 'stop': stop, 'production_installed': False, 'visual_feasibility': 'not evaluated by this integrity/cleanup check'}
    write_json(REPORT / 'runtime-validation.json', result)
    assert not changed and not user_changed and not issues and not stop['still_running'] and not stop['remaining_helpers'], result
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--prepare', type=Path)
    p.add_argument('--profile', type=Path)
    p.add_argument('--console')
    p.add_argument('--capture')
    p.add_argument('--verify', type=Path)
    a = p.parse_args()
    if a.prepare:
        prepare(a.prepare)
    elif a.verify:
        verify(a.verify)
    elif a.profile:
        if a.console:
            console(a.profile, a.console)
        if a.capture:
            capture(a.profile, a.capture)
    else:
        p.error('Choose --prepare, --profile, or --verify')
