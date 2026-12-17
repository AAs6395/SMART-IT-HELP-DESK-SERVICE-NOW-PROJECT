# AWS Deployment Guide — ResolveDesk AI

## Recommended Production Topology

1. **Compute**: AWS ECS Fargate (or EC2 with Docker Compose) behind an Application Load Balancer (ALB) with HTTPS via ACM.
2. **Database**: Amazon RDS for PostgreSQL 16 (Multi-AZ) storing relational ITSM, audit, and model version tables.
3. **Cache & Rate Limiting**: Amazon ElastiCache for Redis 7.
4. **Vector Store**: Qdrant Cloud or self-hosted Qdrant on ECS with EBS persistent storage.
5. **Frontend Hosting**: Build `frontend/dist` and host via Amazon S3 + CloudFront CDN (or serve via `Dockerfile.frontend` on ECS).
6. **Secrets Management**: Store `SECRET_KEY`, `DATABASE_URL`, `GEMINI_API_KEY`, `SERVICENOW_USERNAME`, and `SERVICENOW_PASSWORD` in AWS Secrets Manager and inject into ECS Task Definitions.

## Deployment Steps (AWS CLI + ECR + ECS)

```bash
# 1. Authenticate to ECR
aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin <ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com

# 2. Build & Push Backend Image
docker build -f Dockerfile.backend -t resolvedesk-backend:latest .
docker tag resolvedesk-backend:latest <ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com/resolvedesk-backend:latest
docker push <ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com/resolvedesk-backend:latest

# 3. Build & Push Frontend Image
docker build -f Dockerfile.frontend -t resolvedesk-frontend:latest .
docker tag resolvedesk-frontend:latest <ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com/resolvedesk-frontend:latest
docker push <ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com/resolvedesk-frontend:latest

# 4. Run Alembic database migrations against RDS PostgreSQL
DATABASE_URL="postgresql+psycopg2://<user>:<pass>@<rds-endpoint>:5432/resolvedesk" alembic -c backend/alembic.ini upgrade head
```

## Monitoring & Health Checks

- Configure ALB target group health check to `GET /health` expecting HTTP `200`.
- Forward container stdout/stderr logs to Amazon CloudWatch Logs (`/ecs/resolvedesk-ai`).
- Alert on `5xx` spikes, Redis connection errors, and ServiceNow sync failures (`servicenow_sync_logs.status = 'failed'`).
