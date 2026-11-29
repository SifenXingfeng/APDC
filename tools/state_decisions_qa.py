"""Independent state decision checks and private native-engine QA."""
from pathlib import Path
import argparse
from state_decisions_v2_qa import check,prepare,verify,ui
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--prepare',type=Path);p.add_argument('--verify',type=Path)
 p.add_argument('--profile',type=Path);p.add_argument('--click',nargs=2,type=int);p.add_argument('--hover',nargs=2,type=int);p.add_argument('--capture',default='ui')
 a=p.parse_args()
 if a.prepare:prepare(a.prepare)
 elif a.verify:verify(a.verify)
 elif a.profile:ui(a.profile,a.hover or a.click,a.capture,bool(a.hover))
 else:check()
