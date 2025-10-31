# S3 Document Management Frontend

React + TypeScript + Vite frontend for AWS S3 file management.

## Features

- Drag-and-drop file upload
- Browse and search files
- Download and delete files
- Real-time upload progress
- Responsive design with TailwindCSS

## Tech Stack

- **Framework**: React 18
- **Build Tool**: Vite
- **Language**: TypeScript
- **Styling**: TailwindCSS
- **Icons**: Lucide React
- **HTTP Client**: Axios
- **Routing**: React Router DOM

## Prerequisites

- Node.js 18+
- Backend API running on port 8001

## Quick Start

```bash
# Install dependencies
npm install

# Start dev server (port 3001)
npm run dev

# Or use Makefile
make run
```

## Available Commands

### Development

```bash
make run          # Start dev server on port 3001
make dev          # Alias for 'make run'
make build        # Build production bundle
make preview      # Preview production build
make stop         # Stop the dev server
make status       # Check if server is running
```

### Setup & Maintenance

```bash
make install      # Install dependencies
make lint         # Run ESLint
make clean        # Stop server and clean build artifacts
```

## Project Structure

```
frontend/
├── src/
│   ├── api/              # API client
│   │   └── s3Api.ts      # S3 API methods
│   ├── components/       # Reusable components
│   │   ├── FileUploadZone.tsx
│   │   └── FileTable.tsx
│   ├── pages/            # Page components
│   │   ├── UploadPage.tsx
│   │   └── BrowsePage.tsx
│   ├── types/            # TypeScript types
│   │   └── s3.ts
│   ├── App.tsx           # Main app with routing
│   └── main.tsx          # Entry point
├── tailwind.config.js    # TailwindCSS config
├── vite.config.ts        # Vite config (port 3001)
└── Makefile              # Development commands
```

## Pages

### Upload Page (`/upload`)
- Drag-and-drop upload zone
- Multi-file selection
- Real-time upload progress
- File size display

### Browse Page (`/browse`)
- Searchable file table
- Sort by name, size, or date
- Preview, download, delete actions
- Refresh functionality

## API Integration

The frontend connects to the backend API at `http://localhost:8001`:

- `GET /api/s3/files` - List all files
- `POST /api/s3/upload` - Upload file
- `DELETE /api/s3/delete/:key` - Delete file
- `GET /api/s3/download/:key` - Download file
- `GET /api/s3/presigned/:key` - Get presigned URL
- `GET /api/s3/metadata/:key` - Get file metadata

## Configuration

### Port Configuration
Port is configured in `vite.config.ts`:
```typescript
server: {
  port: 3001,
  host: true,
}
```

### API Base URL
API endpoint is configured in `src/api/s3Api.ts`:
```typescript
const API_BASE_URL = 'http://localhost:8001';
```

## Development

```bash
# Install dependencies
npm install

# Start dev server with hot reload
npm run dev

# Build for production
npm run build

# Preview production build
npm run preview

# Run linter
npm run lint
```

## Production Build

```bash
# Build optimized bundle
make build

# Output will be in dist/ directory
# Serve with any static file server

# Preview the build
make preview
```

## Deployment

The production build can be deployed to:
- Static hosting (Vercel, Netlify, GitHub Pages)
- S3 + CloudFront
- Docker container with nginx

## Environment Variables

Currently no environment variables required. API base URL is hardcoded to `http://localhost:8001`.

For production, consider using:
```typescript
const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8001';
```

Then create `.env` files:
```bash
# .env.development
VITE_API_URL=http://localhost:8001

# .env.production
VITE_API_URL=https://api.your-domain.com
```

## Troubleshooting

### Port 3001 already in use
```bash
make stop
# Or manually kill process
lsof -ti:3001 | xargs kill -9
```

### Cannot connect to backend
- Ensure backend is running on port 8001
- Check CORS configuration in backend `.env`
- Verify `CORS_ORIGINS` includes `http://localhost:3001`

### Build fails
```bash
# Clear cache and reinstall
make clean
rm -rf node_modules package-lock.json
npm install
```
