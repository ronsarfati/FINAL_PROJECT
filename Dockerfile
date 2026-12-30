FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY wsgi.py .
COPY deploy/gunicorn.conf.py deploy/
COPY app app
CMD ["gunicorn", "-c", "deploy/gunicorn.conf.py", "wsgi:online_app()"]
