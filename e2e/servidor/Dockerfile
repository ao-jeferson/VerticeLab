# Imagens do servidor descartável, a partir da imagem do painel. Ver servidor/subir.js.
ARG PAINEL
FROM ${PAINEL} AS painel
# Certificado dos serviços externos simulados. O painel confia nele só nesta imagem de teste.
RUN openssl req -x509 -newkey rsa:2048 -nodes -days 3650 -subj "/CN=VerticeLab E2E" \
      -addext "subjectAltName=DNS:git.e2e.test,DNS:api.open-meteo.com,DNS:geocoding-api.open-meteo.com,DNS:api.ipify.org,DNS:raw.githubusercontent.com,DNS:ntfy.e2e.test,DNS:api.telegram.org,DNS:registry-1.docker.io" \
      -keyout /etc/ssl/e2e.key -out /usr/local/share/ca-certificates/e2e.crt \
    && update-ca-certificates
ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt

FROM painel AS simulado
COPY simulado.py /e2e/simulado.py
CMD ["python", "-u", "/e2e/simulado.py"]
