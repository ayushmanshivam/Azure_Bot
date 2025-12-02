#!/bin/bash

echo "Installing dependencies..."
pip install --upgrade pip
pip install -r /home/site/wwwroot/requirements.txt

echo "Starting app..."
gunicorn app:app -k uvicorn.workers.UvicornWorker --bind=0.0.0.0:${PORT}
