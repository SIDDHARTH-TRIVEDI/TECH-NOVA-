# The official Blockscout image, plus Node.js and the Solidity compiler that its own contract check calls but does not
# contain. With both on board, a contract can be checked without internet access.
FROM ghcr.io/blockscout/blockscout:9.0.2 AS indexer
USER root
RUN apk add --no-cache nodejs npm \
 && cd /app/lib/explorer-9.0.2/priv \
 && npm install --no-save --no-audit --no-fund solc@0.8.39 \
 && mkdir -p solc_compilers \
 && ln -s ../node_modules/solc/soljson.js solc_compilers/v0.8.39+commit.ce47f2c8.js \
 && node -e "const v=require('./node_modules/solc').version(); if(!v.startsWith('0.8.39+commit.ce47f2c8')) throw v" \
 && apk del npm
USER blockscout

# Blockscout's pages load their code viewer (Monaco, MIT licence) from the internet. This copy makes them work offline.
FROM node:24-bookworm-slim AS viewer
WORKDIR /viewer
RUN npm install --no-audit --no-fund monaco-editor@0.52.2

FROM nginx:1.29-alpine AS web
COPY --from=viewer /viewer/node_modules/monaco-editor/min/vs /usr/share/nginx/monaco/vs
COPY --from=viewer /viewer/node_modules/monaco-editor/LICENSE /usr/share/nginx/monaco/LICENSE
COPY nginx.conf rpc.js /etc/nginx/
