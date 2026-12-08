#!/usr/bin/env bash
set -euo pipefail

# Instalador local SIN descarga de modelos IA.
# Compila sd-cli en CPU para el MacBook Intel y deja el ejecutable disponible en ~/bin.
BASE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE="$BASE/herramientas/stable-diffusion.cpp"
BINARY="$SOURCE/build/bin/sd-cli"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "Este instalador es para macOS."; exit 2
fi
if [[ "$(uname -m)" != "x86_64" ]]; then
  echo "Advertencia: instalador pensado para Mac Intel; arquitectura detectada: $(uname -m)"
fi
for cmd in git cmake clang clang++; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Falta $cmd."
    if [[ "$cmd" == "cmake" ]] && command -v port >/dev/null 2>&1; then
      echo "Instala CMake con: sudo port install cmake"
    elif [[ "$cmd" == "clang" || "$cmd" == "clang++" ]]; then
      echo "Instala herramientas de Apple con: xcode-select --install"
    fi
    exit 2
  fi
done

echo "=== Sistema ==="
sw_vers
echo "Arquitectura: $(uname -m)"
echo "Memoria física (GiB): $(sysctl -n hw.memsize | awk '{printf "%.1f", $1/1024/1024/1024}')"
echo "Espacio disponible en GB:"
df -g "$BASE" | tail -1 | awk '{print $4}'
echo "=== Clonación / compilación local ==="
mkdir -p "$BASE/herramientas"
if [[ ! -d "$SOURCE/.git" ]]; then
  git clone --depth 1 --recurse-submodules --shallow-submodules \
    https://github.com/leejet/stable-diffusion.cpp.git "$SOURCE"
else
  echo "Usando código ya descargado en: $SOURCE"
  git -C "$SOURCE" submodule update --init --recursive
fi
cmake -S "$SOURCE" -B "$SOURCE/build" \
  -DCMAKE_BUILD_TYPE=Release \
  -DSD_METAL=OFF -DSD_WEBP=OFF -DSD_WEBM=OFF -DSD_OPENSSL=OFF
cmake --build "$SOURCE/build" --config Release --parallel 2
if [[ ! -x "$BINARY" ]]; then
  echo "Compilación finalizada sin encontrar $BINARY"; exit 3
fi

mkdir -p "$HOME/bin"
if [[ -e "$HOME/bin/sd-cli" && ! -L "$HOME/bin/sd-cli" ]]; then
  echo "Ya existe ~/bin/sd-cli y no se reemplazó."
else
  ln -sfn "$BINARY" "$HOME/bin/sd-cli"
fi
echo "=== BINARIO LOCAL COMPILADO ==="
ls -lh "$BINARY"
echo
echo 'Para habilitarlo en esta terminal, ejecuta:'
echo 'export PATH="$HOME/bin:$PATH"'
echo 'sd-cli --help | head -20'
echo
echo "AVISO: los pesos Wan VACE, UMT5 y VAE NO se descargaron."
echo "Con 8 GB de RAM no está demostrada la viabilidad de una generación completa."
