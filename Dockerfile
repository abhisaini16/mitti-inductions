FROM mcr.microsoft.com/playwright:v1.49.1-noble

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci --omit=dev

COPY . .

ENV NODE_ENV=production
ENV MITTI_HEADLESS=1

# ENTRYPOINT (not CMD) so Cloud Run --args / container overrides become run-job.js arguments.
ENTRYPOINT ["node", "commands/cloud/run-job.js"]
