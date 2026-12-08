#!/bin/sh
# Pégalo en el campo "Setup script" del entorno de claude.ai/code. Corre una vez por snapshot del entorno, antes de
# que arranque Claude Code, desde /home/user y no desde el repo. Si falla, el hook SessionStart
# (scripts/session-start.sh) vuelve a correr scripts/setup.sh y avisa con un WARNING.
set -eu
cd /home/user/salon-studio   # donde claude.ai/code clona el repo
bash scripts/setup.sh
