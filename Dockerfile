FROM python:3.11-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1     PYTHONUNBUFFERED=1     AMF_UI_HOST=0.0.0.0     AMF_UI_PORT=8765     EXPOSURE_HOST=0.0.0.0     EXPOSURE_PORT=8080

COPY . /app

# Generate initial EXPOSURE workspace & room transcript during image build
RUN python -m amf.run --quiet

EXPOSE 8765 8080

CMD ["python", "-m", "amf.ui_server"]
