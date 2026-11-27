"""MAINTAIN AI backend package (Stage 3).

FastAPI backend serving the frozen Stage 2 Decision Tree pipeline:

- ``backend.app.main``         application factory + lifespan (model load, DB init)
- ``backend.app.config``       documented settings (env / .env file, safe defaults)
- ``backend.app.errors``       structured error envelope + exception handlers
- ``backend.app.routes``       API routers (health, data, model, predictions)
- ``backend.app.schemas``      Pydantic request/response models
- ``backend.app.services``     prediction, model lifecycle, analytics, history services
- ``backend.app.db``           SQLite connection management, schema init, repositories

Design boundaries (Stage 3 authorization section 4): the backend never duplicates
preprocessing or prediction logic (it reuses ``ml.predict``), never retrains,
never recalculates benchmark metrics at request time, and only loads trusted,
checksum-verified local artifacts.
"""
