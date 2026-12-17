FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOST=0.0.0.0 PORT=3002 DB_PATH=/app/data/app.db
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 foldnote && mkdir data && chown foldnote:foldnote data
COPY kit ./kit
COPY web ./web
COPY run.sh manage.sh manage.py ./
RUN chmod -R a+rX kit web && chmod 755 run.sh manage.sh && chmod 644 manage.py
USER foldnote
VOLUME ["/app/data"]
EXPOSE 3002
HEALTHCHECK --interval=30s --timeout=4s --start-period=5s CMD python -c "import urllib.request,os; urllib.request.urlopen('http://127.0.0.1:'+os.environ['PORT']+'/health',timeout=3)"
CMD ["./run.sh"]
