# SRS §4: PostgreSQL + PostGIS · DEC P-27: pgvector para los embeddings de DECORATION_CATALOG (Sprint 6)
# La imagen base es Debian bullseye: el repositorio de PostgreSQL ya la sirve desde su archivo.
FROM postgis/postgis:16-3.4
RUN echo "deb [ signed-by=/usr/local/share/keyrings/postgres.gpg.asc ] http://apt-archive.postgresql.org/pub/repos/apt bullseye-pgdg-archive main" > /etc/apt/sources.list.d/pgdg.list \
 && apt-get update \
 && apt-get install -y --no-install-recommends postgresql-16-pgvector \
 && rm -rf /var/lib/apt/lists/*
