# GRIDMET Daily Soil Water Balance Ke Assets



### Set the project ID

Before deploying or calling the cloud functions, the "project" can be set once with the following call, or passed to each gcloud call.

```
gcloud config set project openet
```

### Deploying the cloud function

```
gcloud functions deploy gridmet-swb-ke-daily-v1 --project openet --no-gen2 --runtime python311 --region us-central1 --entry-point cron_scheduler --trigger-http --allow-unauthenticated --memory 512 --timeout 300 --service-account="openet-assets-queue@openet.iam.gserviceaccount.com" --max-instances 1 --set-env-vars FUNCTION_REGION=us-central1
```

### Calling the cloud function

```
gcloud functions call gridmet-swb-ke-daily-v1 --project openet
```

```
gcloud functions call gridmet-swb-ke-daily-v1 --project openet --data '{"start":"2020-11-01","end":"2020-11-05"}'
```

### Scheduling the job

```
gcloud scheduler jobs update http gridmet-swb-ke-daily-v1 --schedule "2 13 * * *" --uri "https://us-central1-openet.cloudfunctions.net/gridmet-swb-ke-daily-v1" --description "Update Daily GRIDMET SWB Ke" --http-method POST --time-zone "UTC" --project openet --location us-central1 --max-retry-attempts 3 --attempt-deadline 300s --min-backoff=20s
```
