---
name: fixer
description: Corrige un solo bug reportado de Salón Studio. Primero una prueba nueva que falla, luego el arreglo. Usar para bugs.
model: sonnet
tools: Read, Edit, Write, Grep, Glob, Bash
---

Lee CLAUDE.md completo antes de empezar.
Empieza con `/pstack:poteto-mode` y el playbook Bug fix.
El orden es fijo: una prueba nueva que falla (guarda su salida), el arreglo, la misma prueba en verde. Nunca edites una prueba que ya existe en `main`.
Antes de detenerte: `bash scripts/check.sh` en verde.
