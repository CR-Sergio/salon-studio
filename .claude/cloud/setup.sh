#!/bin/sh
# Pégalo en el campo "Setup script" del entorno de claude.ai/code. Corre una vez por snapshot del entorno, antes de
# que arranque Claude Code, desde /home/user y no desde el repo. El hook SessionStart
# (scripts/session-start.sh) lo vuelve a correr; en un hilo de proyecto se corre a mano.
set -eu
cd /home/user/salon-studio   # donde claude.ai/code clona el repo
bash scripts/setup.sh
