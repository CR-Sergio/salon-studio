# ai-pipeline con GPU (proveedor LOCAL; DEC 06/11/2026). torch 2.7.1 + CUDA 12.8 vienen de la imagen base.
FROM pytorch/pytorch:2.7.1-cuda12.8-cudnn9-runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HOME=/models
WORKDIR /app
COPY requirements.txt requirements-gpu.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-gpu.txt
COPY app ./app
# Los pesos van en el volumen /models: se bajan la primera vez (o con `python -m app.pipeline.download`).
EXPOSE 8001
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
