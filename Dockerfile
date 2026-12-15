FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV MONGO_URI=mongodb://mongo:27017 NEO4J_URI=bolt://neo4j:7687
EXPOSE 8501
CMD ["sh", "-c", "python scripts/run_all.py && streamlit run app/dashboard.py --server.address 0.0.0.0 --server.port 8501 --server.headless true"]
