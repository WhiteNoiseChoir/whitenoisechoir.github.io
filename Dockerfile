FROM python:3.12-slim
WORKDIR /app
COPY . /app
ENV PYTHONUNBUFFERED=1
RUN python -m py_compile private-studio/server.py
USER 65534:65534
CMD ["python", "private-studio/server.py"]
