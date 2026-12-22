#!/usr/bin/env python3
"""Local-only HER editorial lifecycle CLI."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from her_platform.editorial import EditorialLifecycle,EditorialError

def main():
 p=argparse.ArgumentParser(description='Validate and approve a HER content package')
 p.add_argument('command',choices=['validate','status','approve-content','approve-visual','reject','verify']); p.add_argument('package_dir',type=Path); p.add_argument('--reviewer',default=''); p.add_argument('--note',default=''); p.add_argument('--visual-dir',type=Path,default=None,help='Rendered ready_slides directory'); a=p.parse_args(); life=EditorialLifecycle(a.package_dir)
 try:
  if a.command=='validate':
   errors=life.validate(); print(json.dumps({'valid':not errors,'errors':errors},indent=2));
   if errors: raise SystemExit(1)
  elif a.command=='status': print(json.dumps(life.status(),indent=2))
  elif a.command=='verify':
   ok=life.verify_frozen(a.visual_dir); print('[PASS] approved snapshot matches' if ok else '[FAIL] no approved snapshot or package changed')
   if not ok: raise SystemExit(1)
  elif a.command=='approve-content':
   if not a.reviewer: p.error('--reviewer is required')
   print(json.dumps(life.approve_content(a.reviewer,a.note),indent=2))
  elif a.command=='approve-visual':
   if not a.reviewer: p.error('--reviewer is required')
   if a.visual_dir is None: p.error('--visual-dir is required for approve-visual')
   print(json.dumps(life.approve_visual(a.reviewer,a.note,a.visual_dir),indent=2))
  elif a.command=='reject':
   if not a.reviewer or not a.note: p.error('--reviewer and --note are required')
   print(json.dumps(life.reject(a.reviewer,a.note),indent=2))
 except EditorialError as e: print(f'[BLOCKED] {e}',file=sys.stderr); raise SystemExit(2)
if __name__=='__main__': main()
