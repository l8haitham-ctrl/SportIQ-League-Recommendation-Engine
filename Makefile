.PHONY: install dev test lint docker-up docker-down clean

# Install dependencies
install:
	pip install -r requirements.txt

# Run the Flask dev server
dev:
	python app.py

# Run with Gunicorn (production)
prod:
	gunicorn app:app --bind 0.0.0.0:5000 --workers 4

# Run tests
test:
	pytest tests/ -v --tb=short

# Run tests with coverage
coverage:
	pytest tests/ -v --cov=. --cov-report=term-missing --tb=short

# Docker full-stack
docker-up:
	docker-compose up --build -d

docker-down:
	docker-compose down

# Clean caches
clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
