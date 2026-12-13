FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY api.py workflow.py policy.py dashboard.py samples.json test_demo.py ./
USER 10001
ENV HOME=/tmp
CMD ["uvicorn","api:app","--host","0.0.0.0"]
