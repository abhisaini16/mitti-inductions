#!/usr/bin/env bash
# Build and deploy the Mitti induction job and its Telegram bot. Safe to re-run.
# Run from the repo root:  bash cloud/deploy.sh
# One-time setup already done on 19 Nov 2026 (see HANDOFF.md): secrets mitti-logins,
# mitti-telegram-token, mitti-webhook-secret; service accounts mitti-runner and mitti-bot;
# Artifact Registry repo `mitti`; webhook set with cloud/telegram-bot/set-webhook.js.
# Never print secret values. On demand only: no Cloud Scheduler, bot min instances 0.
set -euo pipefail
P=cbr-automation-510513; L=australia-southeast1
TAG=$(git rev-parse --short HEAD)
REG=$L-docker.pkg.dev/$P/mitti

gcloud builds submit . --tag "$REG/mitti-induction:$TAG" --project $P --region $L
gcloud builds submit cloud/telegram-bot --tag "$REG/mitti-bot:$TAG" --project $P --region $L

gcloud run jobs deploy mitti-induction --project $P --region $L \
  --image "$REG/mitti-induction:$TAG" \
  --service-account mitti-runner@$P.iam.gserviceaccount.com \
  --cpu 1 --memory 2Gi --task-timeout 45m --max-retries 0 --tasks 1 \
  --set-env-vars MITTI_LOGINS_FILE=/secrets/mitti-logins,MITTI_HEADLESS=1,TZ=Australia/Sydney \
  --set-secrets /secrets/mitti-logins=mitti-logins:latest,TELEGRAM_BOT_TOKEN=mitti-telegram-token:latest,TELEGRAM_CHAT_ID=telegram-chat-id:latest \
  --args list,--login,Abhi

gcloud run deploy mitti-bot --project $P --region $L --image "$REG/mitti-bot:$TAG" \
  --service-account mitti-bot@$P.iam.gserviceaccount.com --allow-unauthenticated \
  --cpu 1 --memory 256Mi --min-instances 0 --max-instances 2 --timeout 60 --concurrency 20 \
  --set-env-vars GCP_PROJECT=$P,GCP_REGION=$L,MITTI_JOB=mitti-induction \
  --set-secrets TELEGRAM_BOT_TOKEN=mitti-telegram-token:latest,TELEGRAM_CHAT_ID=telegram-chat-id:latest,WEBHOOK_SECRET=mitti-webhook-secret:latest
