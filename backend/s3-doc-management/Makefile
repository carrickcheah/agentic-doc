# Makefile for S3 Document Management System
# Manages both backend (port 8001) and frontend (port 3001)

.PHONY: help run stop status clean install backend frontend

# Ports
BACKEND_PORT := 8001
FRONTEND_PORT := 3001

# Default target
help:
	@echo "S3 Document Management System Commands"
	@echo "======================================"
	@echo ""
	@echo "Main Commands:"
	@echo "  make run          - Kill all ports, then start backend + frontend"
	@echo "  make stop         - Stop all services (kill ports 8001 and 3001)"
	@echo "  make status       - Check status of all services"
	@echo ""
	@echo "Individual Services:"
	@echo "  make backend      - Start backend only (port 8001)"
	@echo "  make frontend     - Start frontend only (port 3001)"
	@echo ""
	@echo "Setup:"
	@echo "  make install      - Install dependencies for both services"
	@echo ""
	@echo "Maintenance:"
	@echo "  make clean        - Stop all services and clean build artifacts"

# Stop all services (kill both ports)
down:
	@echo "Stopping all S3 Document Management services..."
	@echo "Killing port $(BACKEND_PORT) (backend)..."
	@lsof -ti:$(BACKEND_PORT) | xargs kill -9 2>/dev/null || true
	@echo "Killing port $(FRONTEND_PORT) (frontend)..."
	@lsof -ti:$(FRONTEND_PORT) | xargs kill -9 2>/dev/null || true
	@echo "All services stopped."

# Run all services (kill ports first, then start with live logs)
run: stop
	@echo ""
	@echo "Starting S3 Document Management System..."
	@echo "========================================"
	@echo ""
	@echo "Backend: http://localhost:$(BACKEND_PORT)"
	@echo "Frontend: http://localhost:$(FRONTEND_PORT)"
	@echo ""
	@echo "Press Ctrl+C to stop all services"
	@echo ""
	@trap 'make down' EXIT INT TERM; \
	(cd backend && .venv/bin/uvicorn src.web_server:app --host 0.0.0.0 --port $(BACKEND_PORT) --reload 2>&1 | sed 's/^/[BACKEND]  /' &) & \
	sleep 3; \
	(cd frontend && npm run dev 2>&1 | sed 's/^/[FRONTEND] /' &) & \
	wait

# Check status of all services
status:
	@echo "S3 Document Management System Status"
	@echo "===================================="
	@echo ""
	@echo -n "Backend (port $(BACKEND_PORT)):  "
	@if lsof -ti:$(BACKEND_PORT) > /dev/null 2>&1; then \
		echo "RUNNING"; \
		curl -sf http://localhost:$(BACKEND_PORT)/health > /dev/null 2>&1 && echo "  Health: OK" || echo "  Health: NOT RESPONDING"; \
	else \
		echo "NOT RUNNING"; \
	fi
	@echo ""
	@echo -n "Frontend (port $(FRONTEND_PORT)): "
	@if lsof -ti:$(FRONTEND_PORT) > /dev/null 2>&1; then \
		echo "RUNNING"; \
		curl -sf http://localhost:$(FRONTEND_PORT) > /dev/null 2>&1 && echo "  Health: OK" || echo "  Health: NOT RESPONDING"; \
	else \
		echo "NOT RUNNING"; \
	fi

# Start backend only
backend:
	@echo "Starting backend on port $(BACKEND_PORT)..."
	@cd backend && make run

# Start frontend only
frontend:
	@echo "Starting frontend on port $(FRONTEND_PORT)..."
	@cd frontend && make run

# Install dependencies for both services
install:
	@echo "Installing dependencies..."
	@echo ""
	@echo "Installing backend dependencies (Python/uv)..."
	@cd backend && make install
	@echo ""
	@echo "Installing frontend dependencies (Node/npm)..."
	@cd frontend && make install
	@echo ""
	@echo "All dependencies installed!"

# Clean up everything
clean: stop
	@echo "Cleaning up build artifacts..."
	@cd backend && make clean 2>/dev/null || true
	@cd frontend && make clean 2>/dev/null || true
	@rm -f /tmp/s3-backend.log /tmp/s3-frontend.log
	@rm -f /tmp/s3-backend.pid /tmp/s3-frontend.pid
	@echo "Cleanup complete."
