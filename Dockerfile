FROM node:18-alpine AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY daybook ./daybook
COPY docs ./docs
COPY scripts ./scripts
COPY --from=ui /ui/dist ./frontend/dist
COPY frontend/public/samples ./frontend/public/samples
ENV DAYBOOK_DB=/tmp/daybook.db
EXPOSE 7860
CMD ["uvicorn", "daybook.app:app", "--host", "0.0.0.0", "--port", "7860"]
