"""Independent state-decision drawer compiler entry point."""
from pathlib import Path
import argparse
import json
import io
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from pollution import parse,walk,patches
ASSETS=ROOT/'tools/assets/state_decisions'
REPORT=ROOT/'docs/state-decisions/20261122-independent'

def enabled():return (ASSETS/'runtime.json').exists()

def put(path,data):
    import pollution
    pollution._BACKUP=Path((ROOT/'tools/.state-decisions-backup').read_text('utf-8').strip())
    pollution.put(path,data)

def adapt_state_panel(text):
    if any(n.val('name')=='APDC_state_decisions_drawer_hook' for n in walk(parse(text))):return text,[]
    root=next(n for n in walk(parse(text)) if n.val('name')=='countrystateview')
    info=next(n for n in root.children if n.val('name')=='state_info_window')
    hook='containerWindowType = { name = "APDC_state_decisions_drawer_hook" position = { x = 0 y = 0 } size = { width = 0 height = 0 } clipping = no }\n'
    return patches(text,[(info.start,info.start,hook)]),[{'control':'APDC_state_decisions_drawer_hook','layer':'before native background'}]

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--apply',action='store_true')
    p.add_argument('--definitions',type=Path)
    a=p.parse_args()
    if a.apply:
        from state_decisions_independent import apply
        apply(a.definitions)
    else:
        from state_decisions_qa import check
        check()
