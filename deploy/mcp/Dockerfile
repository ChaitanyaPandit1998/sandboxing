FROM node@sha256:115c0283a4266dd3efe6c0cd3841738842d8fd66fb8b4fd2eebbaee2ff7d27b8 AS runtime
WORKDIR /bundle
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --omit=dev
FROM poc-approved-agent-base:local
COPY --from=runtime /usr/local/bin/node /opt/mcp-fixture/node
COPY --from=runtime /bundle/node_modules /opt/mcp-fixture/node_modules
COPY handbook.md /opt/mcp-fixture/docs/handbook.md
