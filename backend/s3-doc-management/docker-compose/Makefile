# Makefile for S3 Document Management Docker Operations
# Manages Docker Compose services for backend and frontend containers

.PHONY: help build up down restart logs ps clean rebuild status test health

# Docker Compose file location
COMPOSE_FILE := ../docker-compose.yml
COMPOSE := docker-compose -f $(COMPOSE_FILE)

# Default target
help:
	@echo "S3 Document Management Docker Commands"
	@echo "======================================"
	@echo ""
	@echo "Building & Starting:"
	@echo "  make build        - Build all Docker images"
	@echo "  make up           - Start all containers in detached mode"
	@echo "  make start        - Alias for 'make up'"
	@echo "  make run          - Build and start containers"
	@echo ""
	@echo "Stopping & Cleaning:"
	@echo "  make down         - Stop and remove all containers"
	@echo "  make stop         - Alias for 'make down'"
	@echo "  make restart      - Restart all containers"
	@echo "  make clean        - Remove containers, networks, and volumes"
	@echo "  make clean-all    - Remove everything including images"
	@echo ""
	@echo "Monitoring:"
	@echo "  make logs         - View logs from all containers"
	@echo "  make logs-f       - Follow logs in real-time"
	@echo "  make logs-backend - View backend logs only"
	@echo "  make logs-frontend- View frontend logs only"
	@echo "  make ps           - List running containers"
	@echo "  make status       - Show container status"
	@echo ""
	@echo "Rebuilding:"
	@echo "  make rebuild      - Rebuild and restart all containers"
	@echo "  make rebuild-backend  - Rebuild backend only"
	@echo "  make rebuild-frontend - Rebuild frontend only"
	@echo ""
	@echo "Testing:"
	@echo "  make test         - Test all service endpoints"
	@echo "  make health       - Check health status"
	@echo ""
	@echo "Shell Access:"
	@echo "  make shell-backend  - Open shell in backend container"
	@echo "  make shell-frontend - Open shell in frontend container"

# Build Docker images
build:
	@echo "Building Docker images..."
	$(COMPOSE) build

# Build with no cache
build-no-cache:
	@echo "Building Docker images (no cache)..."
	$(COMPOSE) build --no-cache

# Start containers in detached mode
up:
	@echo "Starting containers..."
	$(COMPOSE) up -d
	@echo "Containers started successfully!"
	@echo "Backend:  http://localhost:8001"
	@echo "Frontend: http://localhost:3001"

# Alias for up
start: up

# Build and start
run: build up

# Stop and remove containers
down:
	@echo "Stopping containers..."
	$(COMPOSE) down
	@echo "Containers stopped and removed."

# Alias for down
stop: down

# Restart containers
restart:
	@echo "Restarting containers..."
	$(COMPOSE) restart
	@echo "Containers restarted."

# View logs
logs:
	$(COMPOSE) logs --tail=100

# Follow logs in real-time
logs-f:
	$(COMPOSE) logs -f

# Backend logs only
logs-backend:
	$(COMPOSE) logs backend --tail=100

# Frontend logs only
logs-frontend:
	$(COMPOSE) logs frontend --tail=100

# Follow backend logs
logs-backend-f:
	$(COMPOSE) logs -f backend

# Follow frontend logs
logs-frontend-f:
	$(COMPOSE) logs -f frontend

# List running containers
ps:
	$(COMPOSE) ps

# Show container status
status:
	@echo "Container Status:"
	@echo "================"
	@$(COMPOSE) ps
	@echo ""
	@echo "Health Checks:"
	@echo "=============="
	@echo -n "Backend:  "
	@curl -sf http://localhost:8001/health > /dev/null && echo "Healthy" || echo "Unhealthy"
	@echo -n "Frontend: "
	@curl -sf http://localhost:3001 > /dev/null && echo "Healthy" || echo "Unhealthy"

# Remove containers and networks
clean:
	@echo "Cleaning up containers and networks..."
	$(COMPOSE) down -v
	@echo "Cleanup complete."

# Remove everything including images
clean-all:
	@echo "Removing all containers, networks, volumes, and images..."
	$(COMPOSE) down -v --rmi all
	@echo "Complete cleanup done."

# Rebuild all containers
rebuild:
	@echo "Rebuilding all containers..."
	$(COMPOSE) build --no-cache
	$(COMPOSE) up -d
	@echo "Rebuild complete!"

# Rebuild backend only
rebuild-backend:
	@echo "Rebuilding backend..."
	$(COMPOSE) build --no-cache backend
	$(COMPOSE) up -d backend
	@echo "Backend rebuilt!"

# Rebuild frontend only
rebuild-frontend:
	@echo "Rebuilding frontend..."
	$(COMPOSE) build --no-cache frontend
	$(COMPOSE) up -d frontend
	@echo "Frontend rebuilt!"

# Test all endpoints
test:
	@echo "Testing S3 Document Management Services..."
	@echo "=========================================="
	@echo ""
	@echo "Backend Health Check:"
	@curl -s http://localhost:8001/health | jq . || echo "Backend not responding"
	@echo ""
	@echo "Frontend Accessibility:"
	@curl -s -o /dev/null -w "Status: %{http_code}\\n" http://localhost:3001
	@echo ""

# Health check
health:
	@echo "Health Status:"
	@echo "=============="
	@echo -n "Backend:  "
	@curl -sf http://localhost:8001/health && echo "" || echo "Not responding"
	@echo -n "Frontend: "
	@curl -sf -o /dev/null -w "HTTP %{http_code}\\n" http://localhost:3001

# Open shell in backend container
shell-backend:
	$(COMPOSE) exec backend sh

# Open shell in frontend container
shell-frontend:
	$(COMPOSE) exec frontend sh

# Stop local dev servers before starting Docker (cleanup ports)
cleanup-ports:
	@echo "Cleaning up ports 3001 and 8001..."
	@lsof -ti:8001 | xargs kill -9 2>/dev/null || true
	@lsof -ti:3001 | xargs kill -9 2>/dev/null || true
	@echo "Ports cleaned."

# Full reset: cleanup ports, rebuild, and start
reset: cleanup-ports clean rebuild
	@echo "Full reset complete!"

# Quick deploy: stop local, start docker
deploy: cleanup-ports up
	@echo "Deployed to Docker!"
