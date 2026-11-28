# Auto Analyst Backend

The backend is the server behind Auto Analyst. You upload a CSV file. The app looks at the data, runs analysis, and builds a dashboard. You control it through a web API.

This guide shows how to run it with Docker. You don't need to install Python or a database yourself.

## What you need

- **Docker Desktop**, installed and running. [Download it here](https://www.docker.com/products/docker-desktop/).
- **An API key** for the AI model.
- **The `skills` folder must not be empty.** It is a separate Git repository. If it is empty, run `git submodule update --init` from the repo root.

## Step 1: Add your API key (one time)

1. From the `backend` folder, create your secrets file from the example. Skip this step if `values/secret.ini` already exists.

   ```bash
   cp values/secret.ini.example values/secret.ini
   ```

2. Open `values/secret.ini` and replace `<API_KEY_HERE>` with your key.

This file is private. Git ignores it, and it is never copied into the Docker image.

## Step 2: Start the app

From the `backend` folder, run:

```bash
docker compose up -d --build
```

This starts the database and the API. The first run takes a few minutes.

To check that it works, open http://localhost:8000/health. You should see `{"status":"ok"}`.

## Step 3: Create the database tables (one time)

```bash
docker compose --profile migrate run --rm migrator
```

This creates the tables the app needs. It's safe to run again. Run it again after you pull new code that changes the database.

## Step 4: Add yourself as a user (one time)

The app knows who you are by your email. Add your email to the database:

```bash
docker compose exec db psql -U postgres -d auto_analyst -c "INSERT INTO \"user\" (email) VALUES ('you@example.com');"
```

Use your own email in lowercase. Use the same email in every request.

## Step 5: Start using it

1. Open **http://localhost:8000/docs** in your browser. It lists everything the API can do.
2. Click an action, then **Try it out**.
3. Type your email in the **x-user-email** box.
4. Try these, in order:
   - **POST /datasets/**: upload a CSV file. The response includes a `session_id`. Keep it.
   - **POST /sessions/{session_id}/chat**: send a message, for example `{"message": "Generate insights"}`. The app profiles your data in the background right after upload, so wait a moment first.
   - **GET /sessions/{session_id}/dashboard**: get the dashboard HTML.

To upload from the terminal instead:

```bash
curl -X POST http://localhost:8000/datasets/ \
  -H "x-user-email: you@example.com" \
  -F "file=@/path/to/your.csv"
```

To save a dashboard as a file you can open in your browser:

```bash
curl -s -H "x-user-email: you@example.com" http://localhost:8000/sessions/<session_id>/dashboard \
  | python3 -c "import sys, json; open('dashboard.html', 'w').write(json.load(sys.stdin)['dashboard_html'])"
```

## Everyday commands

Run these from the `backend` folder.

| What you want | Command |
|---|---|
| See what's running | `docker compose ps` |
| Watch the API logs | `docker compose logs -f api` |
| Stop everything (data is kept) | `docker compose down` |
| Start again | `docker compose up -d` |
| Start again after code changes | `docker compose up -d --build` |
| Erase the database and start fresh | `docker compose down -v` |

Warning: `docker compose down -v` deletes the database, including users and sessions. Your uploaded files in `backend/data` are kept. Delete that folder too for a full reset.

## Troubleshooting

| Problem | What to do |
|---|---|
| `port is already in use` | Another program uses port 8000 or 5432. Stop it, or change the left number under `ports:` in `docker-compose.yml`, for example `"8001:8000"`. |
| The API keeps restarting | Run `docker compose logs api`. If you see `Model configuration is incomplete`, check that `values/secret.ini` exists and has your key. |
| `Unknown user` (401) | Do Step 4 with the same email you send in the header. |
| `X-User-Email header is required` (401) | Add the `x-user-email` header to the request. |
| `relation "user" does not exist` | Run Step 3. |

## Security note

Login is only the email header for now. Anyone who can reach port 8000 can act as any user. Run this only on your own computer, and don't put it on the internet as it is.

## Files you may edit

- `values/secret.ini`: your API key. Keep it private.
- `values/dev.ini`: settings such as the model name and log level.
- `docker-compose.yml`: services and ports.
