# ⚽ SportIQ — League Recommendation Engine

A full-stack sports web application that lets users browse real football matches across **Premier League**, **La Liga**, and **Ligue 1**, and generates personalized league recommendations based on user interactions.

## Architecture

```text
┌─────────────┐     ┌──────────┐     ┌──────────┐     ┌──────────┐     ┌───────────┐
│  Browser UI │────▶│  Flask   │────▶│  Rsyslog │────▶│  Apache  │────▶│   MinIO   │
│ (HTML/JS)   │◀────│  API     │     │  UDP:514 │     │   NiFi   │     │ (S3 Data) │
└─────────────┘     └────┬─────┘     └──────────┘     └──────────┘     └─────┬─────┘
                         │                                                   │
                         │           ┌──────────┐     ┌──────────┐     ┌─────▼─────┐
                         └──────────▶│  Redis   │◀────│   Kafka  │◀────│  Apache   │
                          (fallback) │          │     │          │     │   Spark   │
                                     └──────────┘     └──────────┘     └───────────┘
```

### Detailed Data Flow 🌊
1. **User Interaction:** A user clicks on a match or favorities a team on the frontend.
2. **Ingestion & Logging:** The Flask API captures the interaction, tags it with a `user_id`, and sends a structured JSON log over UDP port 514 to the **Rsyslog** container.
3. **Data Routing (ETL):** **Apache NiFi** listens to Rsyslog, extracts the JSON log, formats it, and routes it directly to a **MinIO (S3-compatible)** object storage bucket, organizing the data by league and date (`league=.../dt=.../`).
4. **Machine Learning Pipeline:** **Apache Spark (PySpark)** periodically reads the historical JSON logs from MinIO, processes the user's historical browsing behavior using a Logistic Regression model, and predicts their preferred league.
5. **Streaming Results:** Spark outputs its calculated recommendations and a publisher script pushes them into an **Apache Kafka** topic (`user-recommendations`).
6. **High-Speed Caching:** A continuous Python Kafka Consumer (`kafka_consumer.py`) listens to this topic and instantly caches the ML predictions into a **Redis** in-memory datastore.
7. **Delivery:** The next time the Flask application needs to show a recommendation to that user, it queries Redis. Because of the cache, the complex ML prediction is served in milliseconds.
8. **Observability:** Throughout this entire lifecycle, **Prometheus** continuously scrapes API latency, Kafka throughput, and Redis cache hit ratios, visualizing the system health in real-time on **Grafana**.

## Tech Stack

| Layer        | Technology                          |
|--------------|-------------------------------------|
| Frontend     | HTML, CSS, Vanilla JS               |
| Backend      | Python / Flask                      |
| Data API     | TheSportsDB (free tier)             |
| Logging      | Rsyslog (UDP)                       |
| Data Routing | Apache NiFi                         |
| Streaming    | Apache Kafka                        |
| ML Pipeline  | Apache Spark (external)             |
| Cache        | Redis                               |
| WSGI Server  | Gunicorn                            |
| Containers   | Docker / Docker Compose             |
| CI/CD        | GitHub Actions                      |
| Testing      | pytest + pytest-cov                 |

## Features

### Core
- Browse upcoming & past matches across 3 major European leagues
- View live league standings (top 5 per league)
- Personalized league recommendations based on user interactions
- Real-time event logging with structured JSON + Rsyslog forwarding

### Security & Resilience
- **CORS** — Configurable cross-origin resource sharing on all `/api/*` routes
- **Rate Limiting** — 200 req/min global, 30 req/min on `/api/event` (via Flask-Limiter)
- **Input Sanitization** — Control character stripping, length truncation, whitelist validation
- **XSS Prevention** — `escapeHtml()` on all dynamic frontend content
- **Health Check** — `GET /api/health` for Docker, load balancers, and monitoring

### Frontend
- Dark theme with grid background and glassmorphism effects
- Mobile responsive design (breakpoints at 1024px, 768px, 480px)
- League standings tables with team badges, W/D/L stats, and points
- Loading skeletons, toast notifications, recommendation modal
- Smooth micro-animations and hover effects

### DevOps
- **Dockerfile** with Gunicorn (4 workers) for production
- **Docker Compose** with 6 services (Flask, Redis, Kafka, Zookeeper, NiFi, Rsyslog)
- **Makefile** for common tasks (`make dev`, `make test`, `make docker-up`, etc.)
- **GitHub Actions CI** — automated testing, syntax checks, Docker build verification
- **pytest** test suite with coverage reporting

## Quick Start

### Local Development

```bash
# 1. Create a virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
venv\Scripts\activate     # Windows

# 2. Install dependencies
pip install -r requirements.txt

# 3. Start the app
python app.py
```

Open [http://localhost:5000](http://localhost:5000) in your browser.

> **Note:** Without Redis/Kafka running, the app uses simulated recommendations as a fallback.

### Using Make

```bash
make install    # Install dependencies
make dev        # Run Flask dev server
make prod       # Run with Gunicorn (production)
make test       # Run tests
make coverage   # Run tests with coverage report
```

### Docker Compose (Full Stack)

```bash
# Start all services
docker-compose up --build

# Stop all services
docker-compose down
```

This starts Flask (Gunicorn), Redis, Kafka, Zookeeper, Apache NiFi, Rsyslog, and the Kafka consumer.

NiFi UI is available at [https://localhost:8443/nifi](https://localhost:8443/nifi) (login: `admin` / `admin1234567`).

### Running Tests

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ -v --cov=. --cov-report=term-missing
```

## Configuration

All config is managed via environment variables (`.env` file):

| Variable                    | Default                                          | Description                     |
|-----------------------------|--------------------------------------------------|---------------------------------|
| `FLASK_PORT`                | `5000`                                           | Flask server port               |
| `FLASK_DEBUG`               | `true`                                           | Enable debug mode               |
| `RSYSLOG_HOST`              | `localhost`                                      | Rsyslog server host             |
| `RSYSLOG_PORT`              | `514`                                            | Rsyslog UDP port                |
| `SPORTSDB_BASE`             | `https://www.thesportsdb.com/api/v1/json/3`      | TheSportsDB API base URL        |
| `REDIS_HOST`                | `localhost`                                      | Redis host                      |
| `REDIS_PORT`                | `6379`                                           | Redis port                      |
| `KAFKA_BROKER`              | `kafka:9092`                                     | Kafka bootstrap servers         |
| `KAFKA_TOPIC`               | `user-recommendations`                           | Kafka topic for ML results      |
| `KAFKA_GROUP_ID`            | `web-results-service-2`                          | Kafka consumer group            |
| `KAFKA_CONSUMER_TIMEOUT_MS` | `-1`                                             | Consumer timeout (-1 = forever) |
| `CORS_ORIGINS`              | `*`                                              | Allowed CORS origins            |

## API Endpoints

| Method | Endpoint                        | Rate Limit   | Description                          |
|--------|---------------------------------|--------------|--------------------------------------|
| GET    | `/`                             | 200/min      | Serve the main web UI                |
| GET    | `/api/health`                   | 200/min      | Health check (status, version)       |
| GET    | `/api/matches`                  | 200/min      | Upcoming + past matches (all leagues)|
| GET    | `/api/table/<league_name>`      | 200/min      | League standings (top 5)             |
| POST   | `/api/event`                    | **30/min**   | Log a user interaction event         |
| GET    | `/api/recommendations/<user_id>`| 200/min      | Get league recommendation for user   |

## Project Structure

```
sports-app/
├── app.py                    # Flask backend + API routes
├── kafka_consumer.py         # Kafka → Redis consumer
├── requirements.txt          # Python dependencies
├── Makefile                  # Dev/prod/test commands
├── Dockerfile                # Production image (Gunicorn)
├── docker-compose.yml        # Full-stack orchestration
├── .env                      # Environment configuration
├── .gitignore
├── .github/
│   └── workflows/
│       └── ci.yml            # GitHub Actions CI pipeline
├── tests/
│   └── test_app.py           # pytest unit tests
├── static/
│   ├── css/
│   │   └── style.css         # Styles + responsive breakpoints
│   └── js/
│       └── app.js            # Frontend logic + standings
└── templates/
    └── index.html            # Jinja2 HTML template
```

## What's New (v1.1.0)

| Area               | Change                                                         |
|--------------------|----------------------------------------------------------------|
| **Observability**  | Full Prometheus + Grafana stack with 3 custom auto-dashboards  |
| **Testing**        | Added pytest test suite with coverage for all API routes       |
| **CORS**           | All `/api/*` routes support cross-origin requests              |
| **Rate Limiting**  | Global 200/min + 30/min on event ingestion                     |
| **Health Check**   | `GET /api/health` for monitoring and Docker health probes      |
| **Standings UI**   | League standings tables rendered from `/api/table` endpoint    |
| **Responsive**     | Full mobile support with 3 CSS breakpoints (1024/768/480px)    |
| **Data Pipeline**  | Spark ML pipeline computing league recommendations via Kafka   |
| **Gunicorn**       | Production Dockerfile now uses Gunicorn with 4 workers         |
| **Makefile**       | One-command dev, prod, test, docker workflows                  |
| **CI/CD**          | GitHub Actions pipeline for test + Docker build verification   |

## Monitoring & Observability 📊

This project includes a complete metrics and observability stack configured via Docker Compose:

- **Prometheus** (Port `9090`) - Scrapes metrics from the Flask App, Redis, and Kafka.
- **Grafana** (Port `3000`) - Provides real-time dashboards for application health, caching performance, and pipeline throughput.
- **Exporters** - `redis-exporter`, `kafka-exporter`, and `prometheus-flask-exporter`.

### Setting up the Dashboards

Once your Docker containers are running, you can automatically configure Grafana and import all the necessary dashboards using the included Python script:

```bash
# 1. Start the Docker Compose stack
docker compose up -d

# 2. Run the dashboard automation script
python setup_dashboards.py
```

This script will connect to Grafana's API, configure Prometheus as the default Data Source, and build three dashboards:
1. **Flask App Metrics** (`http://localhost:3000/d/flask_app/flask-app-metrics`) - Tracks HTTP request throughput and latency.
2. **Kafka Exporter Overview** (`http://localhost:3000/d/jwPKIsniz/kafka-exporter-overview`) - Tracks the Machine Learning recommendation pipeline.
3. **Redis Dashboard** (`http://localhost:3000/d/2a18573e-65e5-4151-86a1-3ec742ab81d5/imported-dashboard-11818`) - Tracks the cache hit ratio for user recommendations.

## License

MIT
