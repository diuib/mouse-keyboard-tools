#!/bin/zsh
set -eu
cd "$(dirname "$0")"
exec ./Start.command --steady
