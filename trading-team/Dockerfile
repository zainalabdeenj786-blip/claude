FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bot ./bot
COPY my-rules.txt .
ENV DATA_DIR=/data
# The host restarts the container after any crash (set restart policy "always" / "on failure").
CMD ["uvicorn", "bot.app:app", "--host", "0.0.0.0", "--port", "8080"]
