# Vaccine - the deliberately vulnerable target web app.
#
# A tiny Python http.server with two backends (SQLite in-container and MySQL in
# the db container). PyMySQL is only the database driver of the TARGET; the
# vaccine tool itself uses no such thing.

FROM debian:bookworm-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-pymysql python3-cryptography \
 && rm -rf /var/lib/apt/lists/*

COPY app.py /opt/target/app.py
RUN chmod 755 /opt/target/app.py

EXPOSE 8000
CMD ["python3", "/opt/target/app.py"]
