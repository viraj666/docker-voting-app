# ===== Base Image with Python 3.13 =====
FROM python:3.13-slim

# ===== Set Working Directory =====
WORKDIR /opt/voting-app

# ===== Install System Dependencies =====
# build-essential → compilers for Python packages with C extensions
# libpq-dev → PostgreSQL client libraries for psycopg2
RUN apt-get update && apt-get install -y \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# ===== Install Python Dependencies =====
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ===== Copy Project Files =====
COPY . .

# ===== Environment Variables =====
# Flask will look for app.py in the root
ENV FLASK_APP=app.py
ENV FLASK_RUN_HOST=0.0.0.0
ENV FLASK_RUN_PORT=5000

# ===== Expose Port =====
EXPOSE 5000

# ===== Default Command =====
CMD ["flask", "run"]
