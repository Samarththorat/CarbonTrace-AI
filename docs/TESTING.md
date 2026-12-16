# Testing

## Backend

```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
```

## Device agent

```powershell
cd device-agent
py -m unittest discover -s tests -v
```

## Frontend

```powershell
cd frontend
npm run lint
node static syntax/import check
```

Browser and production build verification requires administrator approval for the Rollup native binary and is not bypassed automatically.
