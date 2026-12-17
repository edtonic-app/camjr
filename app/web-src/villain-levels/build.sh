#!/bin/sh
# Builds app/web/villain_levels.js. Needs node: npm i three@0.187 esbuild   (in any folder; point NODE_PATH at its node_modules)
# hero.glb is from the KayKit Adventurers pack by Kay Lousberg (kaylousberg.com), CC0.
set -e
cd "$(dirname "$0")"
esbuild main.js --bundle --minify --format=iife --loader:.glb=base64 --legal-comments=eof --outfile=../../web/villain_levels.js
