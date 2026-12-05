# Imagem de uma agência do ICEIBank. O contexto do build é a raiz do repositório
# (docker-compose.yml), para que o frontend web também entre na imagem.
FROM python:3.13-slim

WORKDIR /app
COPY agencia/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY agencia/src ./src
# app.py procura o frontend dois níveis acima de src/app.py, ou seja, em /frontend.
COPY frontend /frontend

ENV DATA_DIR=/dados \
    PYTHONUNBUFFERED=1
VOLUME /dados

CMD ["python", "-m", "src.app"]
