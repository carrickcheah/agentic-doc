# Makefile for S3 Document Management Frontend
# React + Vite + TypeScript frontend

.PHONY: help run dev build stop status install lint clean

# Default target
help:
	@echo "S3 Document Management Frontend Commands"
	@echo "========================================"
	@echo ""
	@echo "Development:"
	@echo "  make run          - Start dev server on port 3001"
	@echo "  make dev          - Alias for 'make run'"
	@echo "  make build        - Build production bundle"
	@echo "  make preview      - Preview production build"
	@echo "  make stop         - Stop the dev server"
	@echo "  make status       - Check if server is running"
	@echo ""
	@echo "Setup:"
	@echo "  make install      - Install dependencies"
	@echo "  make lint         - Run ESLint"
	@echo ""
	@echo "Maintenance:"
	@echo "  make clean        - Stop server and clean build artifacts"

# Run dev server
run:
	@echo "Starting S3 Frontend dev server on port 3001..."
	@npm run dev

# Alias for run
dev: run

# Build production bundle
build:
	@echo "Building production bundle..."
	@npm run build
	@echo "Build complete. Output in dist/"

# Preview production build
preview:
	@echo "Starting preview server..."
	@npm run preview

# Stop dev server
stop:
	@echo "Stopping dev server..."
	@lsof -ti:3001 | xargs kill -9 2>/dev/null || true
	@echo "Server stopped."

# Check server status
status:
	@echo "Checking dev server status..."
	@if lsof -ti:3001 > /dev/null; then \
		echo "Status: RUNNING on port 3001"; \
		curl -s http://localhost:3001 > /dev/null && echo "Server responding" || echo "Server not responding"; \
	else \
		echo "Status: NOT RUNNING"; \
	fi

# Install dependencies
install:
	@echo "Installing dependencies..."
	@npm install
	@echo "Dependencies installed."

# Run linter
lint:
	@echo "Running ESLint..."
	@npm run lint

# Clean up
clean: stop
	@echo "Cleaning up..."
	@rm -rf dist node_modules/.vite
	@echo "Cleanup complete."
