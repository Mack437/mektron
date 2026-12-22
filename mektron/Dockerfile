ARG BUILD_FROM
FROM ${BUILD_FROM}
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 LANG=C.UTF-8

RUN apk add --no-cache tor ca-certificates
WORKDIR /app
COPY app/requirements.txt .
RUN pip install -r requirements.txt
COPY app/ /app/
COPY run.sh /run.sh
RUN chmod +x /run.sh
EXPOSE 8099
CMD ["/run.sh"]
