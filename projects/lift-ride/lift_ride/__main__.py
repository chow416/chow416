"""Run a fresh simulation with either newly computed or recorded arm paths."""
import argparse
import json
from pathlib import Path
from .ride import FAULTS, run

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--live', action='store_true', help='invoke the offline MoveIt executable')
parser.add_argument('--plans-out', type=Path, help='export both plans after a successful live trip')
parser.add_argument('--detections', type=Path)
parser.add_argument('--fault', choices=FAULTS)
parser.add_argument('--out', type=Path, default=Path('run/ride.json'))
args = parser.parse_args()
if args.plans_out and not args.live:
    parser.error('--plans-out requires --live')
log = run(args.fault, args.live, args.plans_out, args.detections)
args.out.parent.mkdir(parents=True, exist_ok=True)
args.out.write_text(json.dumps(log, separators=(',', ':'), allow_nan=False)+'\n')
print(json.dumps({k:v for k,v in log.items() if k != "frames"}, indent=2))
print(len(log["frames"]), "samples written to", args.out)
raise SystemExit(0 if log['result'] == 'DONE' else 2)
