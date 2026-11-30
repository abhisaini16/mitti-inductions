FROM mcr.microsoft.com/playwright:v1.49.1-noble

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci --omit=dev

# Python harness for the read-only "what's left" run plan (mitti run --format portal)
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-pip && rm -rf /var/lib/apt/lists/*

COPY . .
RUN pip3 install --no-cache-dir --break-system-packages ./agent-harness && python3 -m cli_anything.mitti --help >/dev/null

ENV NODE_ENV=production
ENV MITTI_HEADLESS=1

# ENTRYPOINT (not CMD) so Cloud Run --args / container overrides become run-job.js arguments.
ENTRYPOINT ["node", "commands/cloud/run-job.js"]
