FROM node:24-alpine AS web
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY index.html tsconfig.json vite.config.ts ./
COPY public ./public
COPY src ./src
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=3752 DATA_DIR=/data
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && mkdir /data && chown 1000:1000 /data
COPY app.py gunicorn.conf.py wsgi.py ./
COPY tests ./tests
COPY server ./server
RUN python -m unittest discover tests
COPY --from=web /app/dist ./dist
USER 1000:1000
VOLUME /data
EXPOSE 3752
CMD ["gunicorn", "--config", "gunicorn.conf.py", "wsgi:application"]
