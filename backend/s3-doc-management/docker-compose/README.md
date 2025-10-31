# S3 Document Management - Docker Deployment

Docker setup for S3 Document Management system with 2 containers: Backend (FastAPI) + Frontend (React/nginx).

## Quick Start

```bash
cd /Users/carrickcheah/Project/root_ai/ai_admin/backend/s3-doc-management/docker-compose

# First time setup
make run              # Build and start containers

# Daily usage
make up               # Start containers
make down             # Stop containers
make status           # Check health
```

## Architecture

```
┌────────────────────────────────────┐
│        Docker Environment          │
│                                    │
│  ┌──────────────┐  ┌────────────┐ │
│  │  Frontend    │  │  Backend   │ │
│  │  nginx       │→ │  FastAPI   │ │
│  │  :3001       │  │  :8001     │ │
│  └──────────────┘  └──────┬─────┘ │
│                            ↓        │
└────────────────────────────┼────────┘
                             ↓
                    ┌────────────────┐
                    │     AWS S3     │
                    │  (External)    │
                    └────────────────┘
```

## Containers

### Backend Container
- **Image**: Python 3.12 slim
- **Port**: 8001
- **Framework**: FastAPI + uvicorn
- **Features**:
  - Multi-stage build (builder + production)
  - Non-root user (UID 1001)
  - Health checks every 30s
  - Auto-restart enabled
  - AWS S3 integration

### Frontend Container
- **Image**: nginx Alpine
- **Port**: 3001
- **Framework**: React 18 + Vite
- **Features**:
  - Multi-stage build (Node builder + nginx production)
  - SPA routing with nginx
  - Gzip compression
  - Static asset caching
  - Security headers
  - Non-root user (UID 1001)

## Common Commands

### Starting Services

```bash
make build            # Build images only
make up               # Start containers (detached)
make run              # Build + start in one command
make deploy           # Stop local dev servers, start Docker
```

### Stopping Services

```bash
make down             # Stop and remove containers
make stop             # Alias for down
make restart          # Restart all containers
```

### Monitoring

```bash
make status           # Show container status + health
make ps               # List running containers
make logs             # View last 100 lines
make logs-f           # Follow logs in real-time
make logs-backend     # Backend logs only
make logs-frontend    # Frontend logs only
```

### Rebuilding

```bash
make rebuild              # Full rebuild (no cache)
make rebuild-backend      # Rebuild backend only
make rebuild-frontend     # Rebuild frontend only
```

### Debugging

```bash
make shell-backend        # Open shell in backend container
make shell-frontend       # Open shell in frontend container
make test                 # Test all endpoints
make health               # Quick health check
```

### Cleanup

```bash
make clean                # Remove containers + volumes
make clean-all            # Remove everything including images
make cleanup-ports        # Kill processes on ports 3001/8001
make reset                # Full reset: cleanup + rebuild
```

## Service Endpoints

- **Frontend**: http://localhost:3001
- **Backend**: http://localhost:8001
- **Backend Health**: http://localhost:8001/health
- **Backend API**: http://localhost:8001/api/*

## Environment Variables

Configure in `/backend/.env`:

```bash
# AWS Configuration
AWS_ACCESS_KEY_ID=your-access-key
AWS_SECRET_ACCESS_KEY=your-secret-key
AWS_REGION=ap-southeast-2
S3_BUCKET_NAME=your-bucket-name

# Server Configuration
PORT=8001
CORS_ORIGINS=http://localhost:3001
```

## Troubleshooting

### Port Already in Use

```bash
make cleanup-ports        # Kill local dev servers
make deploy               # Stop local + start Docker
```

### Container Won't Start

```bash
make logs-backend         # Check backend logs
make logs-frontend        # Check frontend logs
make rebuild              # Rebuild everything
```

### AWS Credentials Not Working

Check backend logs:
```bash
make logs-backend

# Expected to see:
# S3 client initialized for bucket: your-bucket-name
```

If authentication fails:
1. Verify `.env` file has correct AWS credentials
2. Check AWS region matches your S3 bucket
3. Restart containers: `make restart`

### Frontend Shows Blank Page

```bash
# Check if frontend container is running
make status

# Check nginx logs
make logs-frontend

# Rebuild frontend
make rebuild-frontend
```

## Development Workflow

### Local Development (Hot Reload)

Use local dev servers for active development:
```bash
cd /Users/carrickcheah/Project/root_ai/ai_admin/backend/s3-doc-management
make run              # Use root Makefile
```

### Testing with Docker

Use Docker for testing production builds:
```bash
cd /Users/carrickcheah/Project/root_ai/ai_admin/backend/s3-doc-management/docker-compose
make deploy           # Switch to Docker
# ... test ...
make down             # Switch back to local
cd .. && make run     # Resume local development
```

### Deployment

```bash
# Build production images
make build

# Tag for registry
docker tag s3-doc-management-backend:latest yourname/s3-doc-backend:v1.0.0
docker tag s3-doc-management-frontend:latest yourname/s3-doc-frontend:v1.0.0

# Push to registry
docker push yourname/s3-doc-backend:v1.0.0
docker push yourname/s3-doc-frontend:v1.0.0
```

## File Structure

```
s3-doc-management/
├── docker-compose/
│   ├── Makefile           # This file - Docker commands
│   └── README.md          # This guide
├── docker-compose.yml     # Container orchestration
├── backend/
│   ├── Dockerfile         # Backend image build
│   ├── .dockerignore      # Files to exclude
│   ├── .env               # Environment variables
│   └── src/               # Python source code
└── frontend/
    ├── Dockerfile         # Frontend image build
    ├── .dockerignore      # Files to exclude
    ├── nginx.conf         # Web server config
    └── src/               # React source code
```

## Health Checks

Docker automatically monitors container health:

- **Backend**: `GET /health` every 30s
- **Frontend**: nginx root check every 30s

View health status:
```bash
make status
# or
docker-compose ps
```

## Performance Tips

1. **Use build cache**: `make build` (not `build-no-cache`)
2. **Multi-stage builds**: Already optimized in Dockerfiles
3. **Resource limits**: Configure in docker-compose.yml if needed
4. **Gzip compression**: Already enabled in nginx.conf

## Security Notes

- Containers run as non-root user (UID 1001)
- `.env` files excluded from Docker build context
- Security headers configured in nginx
- Health checks ensure availability
- Production mode by default
