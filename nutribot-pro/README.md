# NutriBot Pro

An AI-native fitness tracking platform with natural language input, real-time analytics, and intelligent nutrition insights.

## Features

- **AI-Powered Chat**: Log meals, water, and exercise using natural language
- **Real-time Dashboard**: Track calories, macros, and hydration with beautiful visualizations
- **Weekly Analytics**: View your progress over time with detailed charts
- **Smart Goals**: Personalized nutrition goals that adapt to your needs
- **Circuit Breaker Pattern**: Resilient AI service with graceful degradation

## Architecture

```
nutribot-pro/
├── backend/          # Flask API with SQLAlchemy 2.0
│   ├── app/         # Application code
│   │   ├── api/     # REST API routes
│   │   ├── models/  # Database models
│   │   ├── services/# Business logic
│   │   └── ...
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/        # React + TypeScript + Vite
│   ├── src/
│   │   ├── components/  # UI components
│   │   ├── hooks/       # React Query hooks
│   │   ├── stores/      # Zustand stores
│   │   └── ...
│   ├── Dockerfile
│   └── package.json
└── docker-compose.yml
```

## Quick Start

### Prerequisites

- Docker and Docker Compose
- Git

### Setup

1. Clone the repository:
```bash
git clone <repository-url>
cd nutribot-pro
```

2. Create environment file:
```bash
cp backend/.env.example backend/.env
```

3. Start all services:
```bash
docker-compose up --build
```

4. Access the application:
- Frontend: http://localhost:5173
- API Docs: http://localhost:5000/api/v1/docs (when Flask-RESTX is enabled)
- API Health: http://localhost:5000/api/v1/health

### First Time Setup

The Ollama service will automatically download the `llama3.2` model on first startup. This may take a few minutes depending on your internet connection.

## Development

### Backend Development

```bash
cd backend
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
flask --app app run --reload
```

### Frontend Development

```bash
cd frontend
npm install
npm run dev
```

### Database Migrations

```bash
cd backend
flask --app app db migrate -m "Description"
flask --app app db upgrade
```

## API Endpoints

### Authentication
- `POST /api/v1/auth/register` - Register new user
- `POST /api/v1/auth/login` - Login user
- `POST /api/v1/auth/logout` - Logout user
- `POST /api/v1/auth/refresh` - Refresh access token
- `GET /api/v1/auth/me` - Get current user
- `PATCH /api/v1/auth/me` - Update user profile

### Nutrition
- `GET /api/v1/nutrition/logs` - Get nutrition logs
- `POST /api/v1/nutrition/food` - Log food entry
- `POST /api/v1/nutrition/water` - Log water intake
- `POST /api/v1/nutrition/exercise` - Log exercise
- `DELETE /api/v1/nutrition/logs/:id` - Delete log entry
- `GET /api/v1/nutrition/stats/today` - Get today's stats
- `GET /api/v1/nutrition/stats/weekly` - Get weekly stats

### Chat
- `POST /api/v1/chat/message` - Send message to AI
- `GET /api/v1/chat/history` - Get chat history
- `GET /api/v1/chat/sessions` - Get chat sessions
- `DELETE /api/v1/chat/sessions/:id` - Delete session

### Health
- `GET /api/v1/health` - Basic health check
- `GET /api/v1/health/detailed` - Detailed health with dependencies

## Technology Stack

### Backend
- Python 3.11
- Flask 3.0
- SQLAlchemy 2.0
- Flask-JWT-Extended
- Pydantic Settings
- Ollama Python SDK
- Gunicorn + Gevent

### Frontend
- React 18.2
- TypeScript 5.3
- Vite 5.0
- TanStack Query 5.8
- Zustand 4.4
- Tailwind CSS 3.4
- Radix UI
- Recharts 2.10
- Framer Motion

### Infrastructure
- Docker & Docker Compose
- PostgreSQL 15
- Ollama (AI inference)
- Nginx (production)

## Environment Variables

### Backend
```env
FLASK_ENV=development
DEBUG=true
SECRET_KEY=your-secret-key
DATABASE_URL=postgresql://user:pass@host:port/db
JWT_SECRET=your-jwt-secret
OLLAMA_HOST=http://ollama:11434
OLLAMA_MODEL=llama3.2
```

### Frontend
```env
VITE_API_URL=http://localhost:5000/api/v1
```

## Testing

### Backend Tests
```bash
cd backend
pytest
```

### Frontend Tests
```bash
cd frontend
npm test
```

## Production Deployment

1. Update environment variables for production
2. Build and push Docker images
3. Deploy to your cloud provider
4. Configure SSL/TLS certificates
5. Set up monitoring and logging

## License

MIT License - see LICENSE file for details.

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Submit a pull request

## Support

For issues and feature requests, please use the GitHub issue tracker.
