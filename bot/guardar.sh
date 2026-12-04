#!/usr/bin/env bash
# Guarda estado e imágenes en el repositorio sin perderlos aunque alguien haya subido cambios mientras tanto.
set -u
MSG="${1:-Estado $(date +%F_%H%M)}"
git config user.name "debe-saber-bot"
git config user.email "bot@users.noreply.github.com"
git add estado media CONTEXTO.md 2>/dev/null || git add estado media
git diff --cached --quiet || git commit -q -m "$MSG"
for intento in 1 2 3; do
  git fetch -q origin main
  if git rebase -q -X theirs origin/main; then
    :
  else
    git rebase --abort 2>/dev/null
    git merge -q -X ours --no-edit origin/main || true
  fi
  if git push -q origin HEAD:main; then
    echo "Guardado en main"
    exit 0
  fi
  sleep 3
done
echo "No se pudo guardar en main" >&2
exit 1
