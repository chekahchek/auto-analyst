# Auto Analyst

Upload a csv, ask it questions or let it generate visually compelling storyboard for you.

## Setting up

### What you need
- **The `skills` folder must not be empty.** It is a separate Git repository. If it is empty, run `git submodule update --init` from the repo root.

### Step 1: Add your API key

1. From the `backend` folder, create your secrets file from the example. Skip this step if `values/secret.ini` already exists.

   ```bash
   cp values/secret.ini.example values/secret.ini
   ```

2. Open `values/secret.ini` and replace `<API_KEY_HERE>` with your key.

This file is private. Git ignores it, and it is never copied into the Docker image.

### Step 2: Start the app

From the `backend` folder, run:

```bash
docker compose up -d --build
```

### Step 3: Create the database tables (one time)

```bash
docker compose --profile migrate run --rm migrator
```

## Step 4: Add yourself as a user (one time)

The app knows who you are by your email. Add your email to the database:

```bash
docker compose exec db psql -U postgres -d auto_analyst -c "INSERT INTO \"user\" (email) VALUES ('you@example.com');"
```

Use your own email in lowercase. Use the same email in every request.
