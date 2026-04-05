import requests
import time
import json
import logging

logging.basicConfig(level=logging.INFO)

GRAFANA_URL = "http://admin:admin@localhost:3000"

def wait_for_grafana():
    logging.info("Waiting for Grafana to be ready...")
    for _ in range(30):
        try:
            r = requests.get(f"{GRAFANA_URL}/api/health")
            if r.status_code == 200:
                logging.info("Grafana is ready!")
                return True
        except requests.exceptions.ConnectionError:
            pass
        time.sleep(2)
    return False

def setup_datasource():
    logging.info("Configuring Prometheus Data Source...")
    ds_data = {
        "name": "Prometheus",
        "type": "prometheus",
        "url": "http://prometheus:9090",
        "access": "proxy",
        "isDefault": True
    }
    r = requests.post(f"{GRAFANA_URL}/api/datasources", json=ds_data)
    if r.status_code in (200, 409): # 409 is conflict (already exists)
        logging.info("Data Source configured!")
    else:
        logging.error(f"Failed to setup Data Source: {r.text}")

def import_dashboard(dashboard_id):
    logging.info(f"Downloading Dashboard {dashboard_id}...")
    try:
        r = requests.get(f"https://grafana.com/api/dashboards/{dashboard_id}/revisions/latest/download")
        dash_json = r.json()
        
        # Ensure title exists to avoid empty title errors
        if "title" not in dash_json or not dash_json["title"]:
            dash_json["title"] = f"Imported Dashboard {dashboard_id}"
            
        # Prepare inputs based on what the dashboard requires
        inputs = []
        if "__inputs" in dash_json:
            for input_var in dash_json["__inputs"]:
                if input_var["type"] == "datasource":
                    inputs.append({
                        "name": input_var["name"],
                        "type": "datasource",
                        "pluginId": "prometheus",
                        "value": "Prometheus"
                    })
        
        payload = {
            "dashboard": dash_json,
            "overwrite": True,
            "inputs": inputs
        }
        
        logging.info(f"Importing Dashboard {dashboard_id} to Grafana...")
        res = requests.post(f"{GRAFANA_URL}/api/dashboards/import", json=payload)
        if res.status_code == 200:
            logging.info(f"Dashboard {dashboard_id} imported successfully!")
        else:
            logging.error(f"Failed to import {dashboard_id}: {res.text}")
    except Exception as e:
        logging.error(f"Error handling dashboard {dashboard_id}: {e}")

def create_flask_dashboard():
    logging.info("Creating custom Flask Metrics Dashboard...")
    flask_dashboard = {
        "dashboard": {
            "id": None,
            "uid": "flask_app",
            "title": "Flask App Metrics",
            "tags": ["flask"],
            "timezone": "browser",
            "schemaVersion": 16,
            "version": 0,
            "refresh": "5s",
            "panels": [
                {
                    "type": "timeseries",
                    "title": "Total HTTP Requests",
                    "gridPos": {"x": 0, "y": 0, "w": 12, "h": 8},
                    "targets": [{"expr": "flask_http_request_total", "refId": "A"}]
                },
                {
                    "type": "timeseries",
                    "title": "HTTP Requests Duration (Seconds)",
                    "gridPos": {"x": 12, "y": 0, "w": 12, "h": 8},
                    "targets": [{"expr": "rate(flask_http_request_duration_seconds_sum[1m])", "refId": "A"}]
                }
            ]
        },
        "overwrite": True
    }
    r = requests.post(f"{GRAFANA_URL}/api/dashboards/db", json=flask_dashboard)
    if r.status_code == 200:
        logging.info("Flask Dashboard created successfully!")
    else:
        logging.error(f"Failed to create Flask dashboard: {r.text}")

if __name__ == "__main__":
    if wait_for_grafana():
        setup_datasource()
        # Redis Dashboard
        import_dashboard(11818)
        # Kafka Dashboard
        import_dashboard(7589)
        # Custom Flask Dashboard
        create_flask_dashboard()
        logging.info("All dashboards are ready!")
