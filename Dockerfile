FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy project files and pre-populated database
COPY . .

# Expose port
EXPOSE 8000

# Set default passkey if none provided in environment
ENV API_PASSKEY=flagler-palm-coast-1974

# Run the FastAPI server
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
