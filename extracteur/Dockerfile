FROM python:3.12-slim
RUN pip install --no-cache-dir aiohttp==3.10.11 Pillow==11.0.0
WORKDIR /app
COPY server.py .
USER nobody
EXPOSE 8090
CMD ["python", "-u", "server.py"]
