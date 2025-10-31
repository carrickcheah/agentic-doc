.PHONY: build up down restart logs status clean help

# Docker Compose commands for ai-doc-processing service

build:
	@echo "Building ai-doc-processing Docker image..."
	docker-compose -f docker-compose.yml build

up:
	@echo "Starting ai-doc-processing service..."
	docker-compose -f docker-compose.yml up -d
	@echo "Service started on port 8004"
	@echo "Health check: http://localhost:8004/health"

down:
	@echo "Stopping ai-doc-processing service..."
	docker-compose -f docker-compose.yml down

restart: down up
	@echo "Service restarted"

logs:
	@echo "Streaming logs (Ctrl+C to exit)..."
	docker-compose -f docker-compose.yml logs -f

status:
	@echo "Service status:"
	docker-compose -f docker-compose.yml ps

clean:
	@echo "Removing containers, volumes, and images..."
	docker-compose -f docker-compose.yml down -v --rmi local
	@echo "Cleanup complete"

help:
	@echo "Available commands:"
	@echo "  make build    - Build Docker image"
	@echo "  make up       - Start service in background"
	@echo "  make down     - Stop service"
	@echo "  make restart  - Restart service"
	@echo "  make logs     - View service logs"
	@echo "  make status   - Check service status"
	@echo "  make clean    - Remove containers and images"
	@echo "  make help     - Show this help message"
