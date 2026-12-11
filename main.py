from fastapi import FastAPI
from datetime import datetime, timezone

app = FastAPI()

@app.get("/")
def home():
    return {
        "message": "Hybrid Cloud Project - Version 1",
        "status": "Running",
        "utc_time": datetime.now(timezone.utc).isoformat()
    }