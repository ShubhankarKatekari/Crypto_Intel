FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home atlas && mkdir /data && chown atlas /data
COPY *.py ./
COPY static ./static
USER atlas
ENV PORT=8765 DATA_DIR=/data
EXPOSE 8765
CMD ["python","app.py"]
