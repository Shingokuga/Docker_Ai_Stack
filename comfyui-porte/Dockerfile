FROM python:3.12-slim
RUN pip install --no-cache-dir aiohttp==3.10.11
WORKDIR /app
COPY server.py .
USER nobody
EXPOSE 8188
CMD ["python", "-u", "server.py"]
