# Dockerfile
FROM python:3.10-slim

ENV PYTHONUNBUFFERED=1
ENV HOST=0.0.0.0
ENV PORT=5000
WORKDIR /app

# System dependencies (portaudio is required to build PyAudio)
RUN apt-get update && apt-get install -y \
    build-essential cmake libgl1 libglib2.0-0 libsm6 libxext6 libxrender-dev \
    libboost-all-dev portaudio19-dev libportaudio2 curl git && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY . .

EXPOSE 5000

# Note: webcam, microphone, and host window tracking require host/OS access.
# In Docker the app starts but sensors that require hardware are disabled with warnings.
CMD ["python", "app.py"]
