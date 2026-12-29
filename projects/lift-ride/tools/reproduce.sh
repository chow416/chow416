#!/usr/bin/env bash
# Rebuild the planner and infer from pixels. All output stays outside the reference data.
set -eo pipefail
cd "$(dirname "$0")/.."
vision_python="${VISION_PYTHON:-python3}"
if [[ -z "$ROS_DISTRO" ]]; then
  source /opt/ros/jazzy/setup.bash
fi
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export LIFT_PLANNER="$PWD/build/lift_plan"
cmake -S arm -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel "${JOBS:-2}"
"$vision_python" -m vision.demo --output run/vision
python3 -m lift_ride --live --detections run/vision/detections.json --plans-out run/plans --out run/ride.json
"$vision_python" -m unittest discover -s tests -v
"$vision_python" tools/render.py --trace run/ride.json --output run
printf '\nReplay written to %s/run/ride.gif\n' "$PWD"
