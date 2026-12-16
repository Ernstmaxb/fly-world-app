#!/bin/zsh
FLY_WORLD_DIR="${0:A:h}"
cd "$FLY_WORLD_DIR" || exit 1
if [[ ! -x "$FLY_WORLD_DIR/.venv/bin/python" ]]; then
  print "Fly World's Python environment is missing. See README.md for setup."
  read "?Press Return to close."
  exit 1
fi
exec "$FLY_WORLD_DIR/.venv/bin/python" "$FLY_WORLD_DIR/fly_world.py" "$@"
