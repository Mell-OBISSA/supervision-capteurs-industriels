# Une seule image Python pour tous mes programmes (simulateur, collecteur,
# automate et passerelle). Chaque service du docker-compose lance son script.
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY *.py ./

# Je ne lance pas les programmes en root dans le conteneur
RUN useradd --create-home --uid 1000 appli
USER appli

# -u : affichage des print sans tampon, pour voir les logs en direct
ENTRYPOINT ["python", "-u"]
