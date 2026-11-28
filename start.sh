#!/bin/sh
cd /app/temp_measuring2
.  venv/bin/activate
python3 grafana3.py
deactivate
